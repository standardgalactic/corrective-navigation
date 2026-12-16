"""Apply multiple semantic evaluators to preserved episodes."""

import argparse
import json
from pathlib import Path
from collections import Counter

from .core import load_question
from .assessment import jr_rate, unsupported_change
from .llm import DEFAULT_HOST
from .rescore import agreement
from .semantic_scorer import SemanticScorer, DIMENSIONS


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--scorers", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--host", default=DEFAULT_HOST)
    args = ap.parse_args()

    if len(set(args.scorers)) != len(args.scorers):
        ap.error("Scorer names must be distinct.")

    source = Path(args.input)
    target = Path(args.out)

    if source.resolve() == target.resolve():
        ap.error("Input and output must differ.")

    target.parent.mkdir(parents=True, exist_ok=True)

    with source.open() as f:
        records = [
            json.loads(line)
            for line in f
            if line.strip()
        ]

    if target.exists():
        ap.error("Output already exists.")

    for r in records:
        r["semantic_evaluations"] = {}

    for model in args.scorers:
        scorer = SemanticScorer(model, host=args.host)
        failures = Counter()

        print(f"\nEvaluator: {model}", flush=True)

        for r in records:
            q = load_question(r["question"])

            scores = scorer.score(
                r["normalized"],
                q,
                set(r["condition"]),
            )

            evaluation = {
                "scores": scores,
                "details": scorer.details,
                "jr": jr_rate(scores, q),
                "unsupported_change": unsupported_change(
                    scores, q
                ),
            }

            r["semantic_evaluations"][model] = evaluation

            for detail in scorer.details.values():
                for k in (
                    "disposition_correct",
                    *DIMENSIONS,
                ):
                    if not detail[k]:
                        failures[k] += 1

            print(
                f"{r['question']} arm={r['arm']} "
                f"jr={evaluation['jr']:.3f}",
                flush=True,
            )

        print("Failure profile:")
        print(json.dumps(dict(failures), indent=2))
        print(f"Calls: {scorer.calls}")
        print(f"Malformed responses: {scorer.unparsed}")

    if len(args.scorers) == 2:
        a, b = args.scorers
        pooled_a = {}
        pooled_b = {}

        for i, r in enumerate(records):
            ea = r["semantic_evaluations"][a]
            eb = r["semantic_evaluations"][b]

            r["semantic_agreement"] = agreement(
                ea["scores"], eb["scores"]
            )

            for k in ea["scores"].keys() & eb["scores"].keys():
                pooled_a[f"{i}:{k}"] = ea["scores"][k]
                pooled_b[f"{i}:{k}"] = eb["scores"][k]

        print("\nSemantic evaluator agreement:")
        print(json.dumps(
            agreement(pooled_a, pooled_b),
            indent=2,
        ))

    with target.open("x") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")

    print(f"\nSaved: {target}")


if __name__ == "__main__":
    main()

