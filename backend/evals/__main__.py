"""Run the template evaluation sets against one model. See docs/EVALS.md.

    cd backend
    uv run --frozen python -m evals --model ollama/llama3.2
"""

import argparse
import asyncio
import json
import logging
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Dict, List

from .dataset import load_sets
from .runner import CaseResult, parse_model, run_set


def _fraction(value: str) -> float:
    number = float(value)
    if not 0 < number <= 1:
        raise argparse.ArgumentTypeError("must be above 0 and at most 1")
    return number


def _count(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def gate(results: Dict[str, List[CaseResult]], min_pass_rate: float) -> List[str]:
    """Why the evaluation fails; empty means it passes."""
    reasons = []
    for template, cases in results.items():
        errors = sum(1 for c in cases if c.error)
        if errors:
            reasons.append(f"{template}: {errors} run(s) did not complete")
        passed = sum(1 for c in cases if c.passed)
        if passed / len(cases) < min_pass_rate:
            reasons.append(f"{template}: {passed} of {len(cases)} passed, below {min_pass_rate:.0%}")
    return reasons


def summary_markdown(model: str, results: Dict[str, List[CaseResult]], reasons: List[str]) -> str:
    cases = [c for group in results.values() for c in group]
    costs = [c.cost for c in cases]
    cost = "cost unknown" if None in costs else f"${sum(costs):.4f}"
    lines = [
        f"## Template evals: {model}",
        "",
        f"{'Failed' if reasons else 'Passed'}. {sum(c.passed for c in cases)} of {len(cases)} runs passed, "
        f"{sum(c.tokens for c in cases)} tokens, {cost}.",
        "",
        "| Template | Passed | Problems |",
        "|---|---|---|",
    ]
    for template, group in results.items():
        notes = "; ".join(f"`{c.case}`: {c.error or ', '.join(c.problems)}" for c in group if not c.passed)
        notes = " ".join(notes.split()).replace("|", "\\|")
        lines.append(f"| {template} | {sum(c.passed for c in group)} of {len(group)} | {notes} |")
    return "\n".join(lines) + "\n"


def _print_result(result: CaseResult) -> None:
    print(f"  {'PASS' if result.passed else 'FAIL'}  {result.case} ({result.time_ms / 1000:.1f}s)", flush=True)
    if result.error:
        print(f"        {result.error}", flush=True)
    for problem in result.problems:
        print(f"        {problem}", flush=True)
    if result.problems:
        print(f"        answer: {' '.join(result.answer.split())[:300]!r}", flush=True)


async def _run(args, sets) -> int:
    provider, model = args.model
    label = f"{provider}/{model}"
    print(f"Model: {label}")
    results = {}
    for template in args.template or sorted(sets):
        print(template, flush=True)
        results[template] = await run_set(sets[template], provider, model, args.repeat, on_result=_print_result)

    reasons = gate(results, args.min_pass_rate)
    print()
    print("FAILED" if reasons else "PASSED")
    for reason in reasons:
        print(f"  {reason}")
    if args.report:
        args.report.write_text(json.dumps({
            "model": label,
            "passed": not reasons,
            "results": [{**asdict(c), "passed": c.passed} for group in results.values() for c in group],
        }, indent=2, ensure_ascii=False), encoding="utf-8")
    if args.summary:
        with args.summary.open("a", encoding="utf-8") as out:
            out.write(summary_markdown(label, results, reasons))
    return 1 if reasons else 0


def main(argv=None) -> int:
    sets = load_sets()
    parser = argparse.ArgumentParser(prog="python -m evals", description="Run the agent template evaluation sets")
    parser.add_argument("--model", required=True, type=parse_model, help="provider/model, e.g. ollama/llama3.2")
    parser.add_argument("--template", action="append", choices=sorted(sets), help="only this template (repeatable)")
    parser.add_argument("--repeat", type=_count, default=1, help="runs of each case (default: 1)")
    parser.add_argument("--min-pass-rate", type=_fraction, default=0.75, help="per template (default: 0.75)")
    parser.add_argument("--report", type=Path, help="write every answer and result to this JSON file")
    parser.add_argument("--summary", type=Path, help="append a Markdown table to this file")
    args = parser.parse_args(argv)
    logging.disable(logging.CRITICAL)
    return asyncio.run(_run(args, sets))


if __name__ == "__main__":
    sys.exit(main())
