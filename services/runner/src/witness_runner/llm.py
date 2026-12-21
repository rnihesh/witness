"""Tool-use loop over Claude (default) or OpenAI, behind one small interface.

The loop is ours (manual loop): we host the sandbox, so every tool runs here and the model only decides.
"""

from __future__ import annotations

import json
import os
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from witness_core.job import Usage

# USD per 1M tokens (input, output). Unknown models cost 0 in reports, never block a run.
PRICES: dict[str, tuple[float, float]] = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
    "gpt-6-luna": (0.10, 0.50),
}

Handler = Callable[[dict[str, Any]], Awaitable[str]]


@dataclass
class Tool:
    name: str
    description: str
    schema: dict[str, Any]
    handler: Handler
    terminal: bool = False  # the loop ends after this tool runs successfully


@dataclass
class LoopResult:
    finished_by: str | None  # name of the terminal tool, None when turns ran out
    final_text: str
    turns: int


@dataclass
class UsageMeter:
    by_model: dict[str, Usage] = field(default_factory=dict)

    def add(self, model: str, input_tokens: int, output_tokens: int) -> None:
        u = self.by_model.setdefault(model, Usage(model=model))
        u.input_tokens += input_tokens
        u.output_tokens += output_tokens
        pin, pout = PRICES.get(model, (0.0, 0.0))
        u.cost_usd = round((u.input_tokens * pin + u.output_tokens * pout) / 1_000_000, 6)

    def summary(self) -> list[Usage]:
        return list(self.by_model.values())

    @property
    def cost_usd(self) -> float:
        return sum(u.cost_usd for u in self.by_model.values())


class TerminalToolError(Exception):
    """Raised by a terminal tool's handler to reject the call and keep the loop going (message goes to the model)."""


def _provider(model: str) -> str:
    return "openai" if model.startswith(("gpt-", "o1", "o3", "o4")) else "anthropic"


async def run_loop(
    *,
    model: str,
    system: str,
    user: str,
    tools: list[Tool],
    meter: UsageMeter,
    max_turns: int = 40,
    on_text: Callable[[str], Awaitable[None]] | None = None,
) -> LoopResult:
    if _provider(model) == "openai":
        turns_done = [0]
        try:
            return await _openai_loop(model, system, user, tools, meter, max_turns, on_text, turns_done)
        except Exception as e:
            # OpenAI's prompt filter sometimes flags ordinary bug reports. Claude gets one fresh try, only when the
            # very first request was blocked (no tool has run, no turns spent), and the switch is logged.
            fallback = os.environ.get("LLM_FALLBACK_MODEL", "claude-haiku-5-5")
            usable = os.environ.get("ANTHROPIC_API_KEY") and _provider(fallback) != "openai"
            if not (_is_policy_block(e) and usable and turns_done[0] == 0):
                raise
            print(f"llm: {model} blocked the first prompt, retrying with {fallback}")  # noqa: T201
            return await _anthropic_loop(fallback, system, user, tools, meter, max_turns, on_text)
    return await _anthropic_loop(model, system, user, tools, meter, max_turns, on_text)


def _is_policy_block(e: Exception) -> bool:
    return getattr(e, "status_code", None) == 400 and "usage policy" in str(e).lower()


async def _call_tool(tool: Tool | None, args: dict[str, Any]) -> tuple[str, bool, bool]:
    """Returns (content, is_error, finished)."""
    if tool is None:
        return "Unknown tool.", True, False
    try:
        out = await tool.handler(args)
        return out, False, tool.terminal
    except TerminalToolError as e:
        return str(e), True, False
    except Exception as e:  # tool bugs and bad inputs go back to the model, never crash the job
        return f"{type(e).__name__}: {e}", True, False


async def _anthropic_loop(model, system, user, tools, meter, max_turns, on_text) -> LoopResult:
    import anthropic

    client = anthropic.AsyncAnthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
    by_name = {t.name: t for t in tools}
    tool_defs = [{"name": t.name, "description": t.description, "input_schema": t.schema} for t in tools]
    tool_defs[-1]["cache_control"] = {"type": "ephemeral"}
    messages: list[dict[str, Any]] = [{"role": "user", "content": user}]
    last_text = ""
    for turn in range(1, max_turns + 1):
        resp = await client.messages.create(
            model=model,
            max_tokens=16000,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            tools=tool_defs,
            messages=messages,
            output_config={"effort": "medium"},
        )
        meter.add(model, resp.usage.input_tokens + (resp.usage.cache_read_input_tokens or 0)
                  + (resp.usage.cache_creation_input_tokens or 0), resp.usage.output_tokens)  # fmt: skip
        messages.append({"role": "assistant", "content": resp.content})
        texts = [b.text for b in resp.content if b.type == "text" and b.text.strip()]
        if texts:
            last_text = texts[-1]
            if on_text:
                await on_text(last_text)
        if resp.stop_reason == "refusal":
            return LoopResult(None, "The model declined this request.", turn)
        calls = [b for b in resp.content if b.type == "tool_use"]
        if not calls:
            if resp.stop_reason == "max_tokens":
                messages.append({"role": "user", "content": "Your reply was cut off. Continue with a tool call."})
                continue
            messages.append({"role": "user", "content": "Use a tool. When you are done, call one of the final tools."})
            continue
        results = []
        finished = None
        for c in calls:
            args = c.input if isinstance(c.input, dict) else {}
            content, is_error, done = await _call_tool(by_name.get(c.name), args)
            results.append({"type": "tool_result", "tool_use_id": c.id, "content": content, "is_error": is_error})
            if done and finished is None:
                finished = c.name
        messages.append({"role": "user", "content": results})
        if finished:
            return LoopResult(finished, last_text, turn)
    return LoopResult(None, last_text, max_turns)


async def _openai_loop(model, system, user, tools, meter, max_turns, on_text, turns_done=None) -> LoopResult:
    import openai

    client = openai.AsyncOpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
    by_name = {t.name: t for t in tools}
    tool_defs = [
        {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.schema}}
        for t in tools
    ]
    messages: list[dict[str, Any]] = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    last_text = ""
    for turn in range(1, max_turns + 1):
        resp = await client.chat.completions.create(model=model, messages=messages, tools=tool_defs)
        if turns_done is not None:
            turns_done[0] = turn
        if resp.usage:
            meter.add(model, resp.usage.prompt_tokens, resp.usage.completion_tokens)
        msg = resp.choices[0].message
        messages.append(msg.model_dump(exclude_none=True))
        if msg.content and msg.content.strip():
            last_text = msg.content
            if on_text:
                await on_text(last_text)
        if not msg.tool_calls:
            messages.append({"role": "user", "content": "Use a tool. When you are done, call one of the final tools."})
            continue
        finished = None
        for c in msg.tool_calls:
            try:
                args = json.loads(c.function.arguments or "{}")
            except json.JSONDecodeError:
                args = None
            if not isinstance(args, dict):
                content, done = "Arguments were not valid JSON. Call the tool again.", False
            else:
                content, _, done = await _call_tool(by_name.get(c.function.name), args)
            messages.append({"role": "tool", "tool_call_id": c.id, "content": content})
            if done and finished is None:
                finished = c.function.name
        if finished:
            return LoopResult(finished, last_text, turn)
    return LoopResult(None, last_text, max_turns)


async def ask_json(*, model: str, system: str, user: str, schema: dict[str, Any], meter: UsageMeter) -> dict:
    """One structured answer (used for small judgments: does this failure match the issue? why this commit?)."""
    result: dict[str, Any] = {}

    async def capture(args: dict[str, Any]) -> str:
        result.update(args)
        return "ok"

    tool = Tool("answer", "Give your answer.", schema, capture, terminal=True)
    await run_loop(model=model, system=system, user=user + "\n\nAnswer by calling the answer tool.",
                   tools=[tool], meter=meter, max_turns=3)  # fmt: skip
    return result
