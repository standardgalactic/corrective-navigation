"""Independent blinded rescoring of preserved experimental episodes."""

import argparse
import json
from pathlib import Path

from .core import load_question
from .llm import DEFAULT_HOST, LLMScorer, chat
from .assessment import jr_rate, unsupported_change


def evaluator_client(host, model, messages, options=None):
    options = dict(options or {})
    options["num_predict"] = 4096
    return chat(host, model, messages, options)


def agreement(primary, secondary):
    a = b = c = d = 0

    for key in primary.keys() & secondary.keys():
        x = bool(primary[key])
        y = bool(secondary[key])

        a += x and y
        b += x and not y
        c += not x and y
        d += not x and not y

    n = a + b + c + d

    if not n:
        return {"n": 0}

    observed = (a + d) / n
    expected = (
        (a + b) * (a + c)
        + (c + d) * (b + d)
    ) / n**2

    return {
        "n": n,
        "both_credit": a,
        "primary_only": b,
        "secondary_only": c,
        "neither": d,
        "agreement": observed,
        "kappa": (
            (observed - expected) / (1 - expected)
            if expected < 1 else None
        ),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--scorer", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--host", default=DEFAULT_HOST)
    args = ap.parse_args()

    source = Path(args.input)
    target = Path(args.out)

    if source.resolve() == target.resolve():
        ap.error("Input and output must be different files.")

    target.parent.mkdir(parents=True, exist_ok=True)

    scorer = LLMScorer(
        args.scorer,
        host=args.host,
        client=evaluator_client,
    )

    pooled_primary = {}
    pooled_secondary = {}

    with source.open() as src, target.open("x") as dst:
        for i, line in enumerate(src):
            if not line.strip():
                continue

            r = json.loads(line)
            q = load_question(r["question"])

            before = scorer.unparsed

            secondary = scorer.score(
                r["normalized"],
                q,
                set(r["condition"]),
            )

            failures = scorer.unparsed - before

            if failures:
                raise RuntimeError(
                    f"Evaluator returned {failures} invalid "
                    "responses. Scoring aborted."
                )

            primary = r["scores"]

            r["secondary_scorer"] = args.scorer
            r["secondary_scores"] = secondary
            r["secondary_jr"] = jr_rate(secondary, q)
            r["secondary_unsupported_change"] = (
                unsupported_change(secondary, q)
            )
            r["evaluator_agreement"] = agreement(
                primary, secondary
            )

            for key in primary.keys() & secondary.keys():
                pooled_primary[f"{i}:{key}"] = primary[key]
                pooled_secondary[f"{i}:{key}"] = secondary[key]

            dst.write(json.dumps(r) + "\n")
            dst.flush()

            print(
                f"{r['question']} arm={r['arm']} "
                f"primary={r['jr']:.3f} "
                f"secondary={r['secondary_jr']:.3f} "
                f"agreement="
                f"{r['evaluator_agreement']['agreement']:.3f}",
                flush=True,
            )

    print("\nPooled evaluator agreement:")
    print(json.dumps(
        agreement(pooled_primary, pooled_secondary),
        indent=2,
    ))

    print(f"\nEvaluator calls: {scorer.calls}")
    print(f"Unparsed responses: {scorer.unparsed}")


if __name__ == "__main__":
    main()

