import asyncio

from witness_runner import llm


class Flagged(Exception):
    status_code = 400

    def __str__(self) -> str:
        return "Invalid prompt: your prompt was flagged as potentially violating our usage policy."


def test_policy_block_falls_back_to_claude(monkeypatch):
    calls = []

    async def openai_loop(*a):
        raise Flagged()

    async def anthropic_loop(model, *a):
        calls.append(model)
        return llm.LoopResult("submit", "", 1)

    monkeypatch.setattr(llm, "_openai_loop", openai_loop)
    monkeypatch.setattr(llm, "_anthropic_loop", anthropic_loop)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    out = asyncio.run(llm.run_loop(model="gpt-6-luna", system="", user="", tools=[], meter=llm.UsageMeter()))
    assert out.finished_by == "submit" and calls == ["claude-haiku-5-5"]


def test_other_errors_still_raise(monkeypatch):
    async def openai_loop(*a):
        raise RuntimeError("boom")

    monkeypatch.setattr(llm, "_openai_loop", openai_loop)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    try:
        asyncio.run(llm.run_loop(model="gpt-6-luna", system="", user="", tools=[], meter=llm.UsageMeter()))
    except RuntimeError:
        return
    raise AssertionError("expected RuntimeError")


def test_no_fallback_after_tools_ran(monkeypatch):
    async def openai_loop(model, system, user, tools, meter, max_turns, on_text, turns_done):
        turns_done[0] = 3
        raise Flagged()

    monkeypatch.setattr(llm, "_openai_loop", openai_loop)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    try:
        asyncio.run(llm.run_loop(model="gpt-6-luna", system="", user="", tools=[], meter=llm.UsageMeter()))
    except Flagged:
        return
    raise AssertionError("expected the block to surface")
