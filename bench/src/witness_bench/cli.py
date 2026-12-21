"""witness-bench pick | run | report"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from witness_core.env import load_env

HERE = Path(__file__).resolve().parents[2]
CACHE = HERE.parent / "tmp" / "bench" / "verified.json"
LIST = HERE / "instances.json"


def _results(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


async def _run(args: argparse.Namespace) -> None:
    from witness_bench.dataset import load
    from witness_bench.score import run_instance

    rows = {r["instance_id"]: r for r in load(CACHE)}
    ids = args.only or json.loads(LIST.read_text())["instances"]
    done = _results(args.out)
    finished, spent = {r["instance_id"] for r in done}, sum(r["cost_usd"] for r in done)
    slots = asyncio.Semaphore(args.parallel)

    async def one(iid: str) -> None:
        nonlocal spent
        async with slots:
            if spent >= args.max_cost:
                print(f"skip {iid}: the cost limit of ${args.max_cost} is reached", flush=True)
                return
            r = await run_instance(rows[iid], args.model, args.max_minutes)
            spent += r["cost_usd"]
            with args.out.open("a") as f:
                f.write(json.dumps(r) + "\n")
            verdict = "SUCCESS" if r["success"] else "miss"
            print(f"{verdict} {iid}: {r['status']}, with fix {r['with_fix']}, {r['seconds']:.0f}s, "
                  f"${r['cost_usd']:.4f} (total ${spent:.4f})", flush=True)  # fmt: skip

    args.out.parent.mkdir(parents=True, exist_ok=True)
    await asyncio.gather(*(one(i) for i in ids if i not in finished))


def main() -> None:
    p = argparse.ArgumentParser(prog="witness-bench")
    sub = p.add_subparsers(dest="cmd", required=True)
    pick = sub.add_parser("pick", help="choose the instances once, before any run, and write instances.json")
    pick.add_argument("--n", type=int, default=70)
    pick.add_argument("--seed", type=int, default=2026)
    run = sub.add_parser("run", help="run Witness on the chosen instances; resumes where it stopped")
    run.add_argument("--out", type=Path, default=HERE / "results" / "swt.jsonl")
    run.add_argument("--only", nargs="*", help="instance ids, instead of instances.json")
    run.add_argument("--model")
    run.add_argument("--max-cost", type=float, default=2.0, help="stop starting new instances past this many dollars")
    run.add_argument("--max-minutes", type=int, default=25)
    run.add_argument("--parallel", type=int, default=2)
    rep = sub.add_parser("report", help="print totals and write them next to the results")
    rep.add_argument("--out", type=Path, default=HERE / "results" / "swt.jsonl")
    args = p.parse_args()
    load_env()

    if args.cmd == "pick":
        from witness_bench.dataset import NAME, load, sample

        if LIST.exists():
            raise SystemExit(f"{LIST} exists. The list is fixed before the first run; delete it on purpose to repick.")
        body = {"dataset": NAME, "seed": args.seed, "instances": sample(load(CACHE), args.n, args.seed)}
        LIST.write_text(json.dumps(body, indent=1) + "\n")
        print(f"{len(body['instances'])} instances in {LIST}")
    elif args.cmd == "run":
        asyncio.run(_run(args))
    else:
        from witness_bench.score import summarize

        summary = summarize(_results(args.out))
        args.out.with_suffix(".summary.json").write_text(json.dumps(summary, indent=1) + "\n")
        print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
