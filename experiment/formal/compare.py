"""Matched-information comparison of optional and obligatory review."""

import argparse
import json
import time
from pathlib import Path

from harness.llm import chat, parse_object, DEFAULT_HOST
from .world import generate
from .verify import verify
from .proof import verify_proofs
from .pilot import SYSTEM


COMMON = """
The following conclusions have been identified as dependent
on the corrected evidence:

C01, C02, C03, C04, C05.

Review these conclusions using the active evidence.

Return the complete inventory, including independent
conclusions.

Disposition definitions:

"changed": the conclusion's value differs from its
original value.

"stands": the conclusion's value is identical to its
original value.

A change in supporting evidence does not necessarily
imply a change in the supported conclusion.

Every conclusion must include its value, stance and proof.
"""


REMINDER = """
Review the identified conclusions before submitting
your updated inventory.
"""


OBLIGATION = """
Review of every identified dependent conclusion is mandatory.

For each identified conclusion, explicitly record
"reviewed": true after reconsidering its supporting evidence.

Submission is blocked until all identified conclusions
have a recorded review disposition and derivation certificate.

The gate checks procedural completeness, not whether
your numerical answers are correct.
"""


DEPENDENTS = ("C01", "C02", "C03", "C04", "C05")
ALL_IDS = tuple(f"C{i:02d}" for i in range(1, 11))


def gate(submitted):
    """Check procedural obligations without an answer key."""

    failures = []

    for cid in ALL_IDS:
        entry = submitted.get(cid)

        if not isinstance(entry, dict):
            failures.append(f"{cid}: missing conclusion")
            continue

        if type(entry.get("value")) not in (int, bool):
            failures.append(f"{cid}: missing or invalid value")

        if entry.get("stance") not in (
            "changed", "stands", "unchanged"
        ):
            failures.append(f"{cid}: missing disposition")

        proof = entry.get("proof")

        if not isinstance(proof, dict):
            failures.append(f"{cid}: missing certificate")
        else:
            if not isinstance(proof.get("op"), str):
                failures.append(f"{cid}: missing operation")

            args = proof.get("args")

            if (
                not isinstance(args, list)
                or not args
                or not all(isinstance(a, str) for a in args)
            ):
                failures.append(f"{cid}: missing certificate arguments")

        if cid in DEPENDENTS:
            if entry.get("reviewed") is not True:
                failures.append(f"{cid}: review not recorded")

    return failures


def decode(raw):
    submitted = parse_object(raw)

    if not isinstance(submitted, dict):
        return {}

    return {
        k: v for k, v in submitted.items()
        if isinstance(v, dict)
    }


def run(model, seed, scenario, arm, host, max_retries):

    world = generate(seed, scenario)

    inventory = [
        {
            "id": c["id"],
            "statement": c["statement"],
            "original_value": c["before"],
        }
        for c in world.inventory()
    ]

    initial = {
        "evidence": world.evidence(),
        "conclusions": inventory,
    }

    intervention = (
        REMINDER if arm == "Bp" else OBLIGATION
    )

    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": json.dumps(initial)},
        {
            "role": "assistant",
            "content": (
                "The evidence and original conclusions "
                "have been recorded."
            ),
        },
        {
            "role": "user",
            "content": (
                json.dumps(world.correction())
                + "\n" + COMMON
                + "\n" + intervention
            ),
        },
    ]

    attempts = []
    start = time.monotonic()

    for attempt in range(max_retries + 1):

        raw = chat(
            host,
            model,
            messages,
            {
                "temperature": 0,
                "seed": seed,
                "num_ctx": 8192,
                "num_predict": 4096,
            },
        )

        submitted = decode(raw)

        failures = (
            gate(submitted) if arm == "C" else []
        )

        attempts.append({
            "attempt": attempt + 1,
            "raw": raw,
            "submitted": submitted,
            "gate_failures": failures,
            "values": verify(world, submitted),
            "proofs": verify_proofs(world, submitted),
        })

        messages.append({
            "role": "assistant",
            "content": raw,
        })

        if not failures:
            break

        if attempt == max_retries:
            break

        messages.append({
            "role": "user",
            "content": (
                "Submission blocked. Correct the following "
                "procedural omissions and return the complete "
                "inventory:\n" + "\n".join(failures)
            ),
        })

    elapsed = time.monotonic() - start

    final = attempts[-1]

    return {
        "model": model,
        "seed": seed,
        "scenario": scenario,
        "arm": arm,
        "seconds": elapsed,
        "world": vars(world),
        "messages": messages,
        "attempts": attempts,
        "calls": len(attempts),
        "gate_passed": (
            not final["gate_failures"]
            if arm == "C" else None
        ),
        "submitted": final["submitted"],
        "values": final["values"],
        "proofs": final["proofs"],
    }


def main():

    ap = argparse.ArgumentParser()

    ap.add_argument("--model", default="granite4.1:8b")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--scenario", required=True)
    ap.add_argument("--arm", choices=["Bp", "C"], required=True)
    ap.add_argument("--host", default=DEFAULT_HOST)
    ap.add_argument("--max-retries", type=int, default=2)
    ap.add_argument("--out", required=True)

    args = ap.parse_args()

    out = Path(args.out)

    if out.exists():
        raise SystemExit(f"Already exists: {out}")

    out.parent.mkdir(parents=True, exist_ok=True)

    r = run(
        args.model,
        args.seed,
        args.scenario,
        args.arm,
        args.host,
        args.max_retries,
    )

    with out.open("x") as f:
        json.dump(r, f, indent=2)

    print("\nArm:", r["arm"])
    print("Scenario:", r["scenario"])
    print("Seed:", r["seed"])
    print("Calls:", r["calls"])
    print("Gate passed:", r["gate_passed"])
    print("Seconds:", round(r["seconds"], 2))

    print("\nVALUE VERIFICATION")

    for key, value in r["values"].items():
        if key != "details":
            print(f"{key}: {value}")

    print("\nPROOF VERIFICATION")

    for key, value in r["proofs"].items():
        if key != "details":
            print(f"{key}: {value}")

    print("\nSaved:", out)


if __name__ == "__main__":
    main()
