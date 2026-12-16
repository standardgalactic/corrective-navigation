"""Minimal formal correction pilot using local Ollama."""

import argparse
import json
import time
from pathlib import Path

from harness.llm import chat, parse_object, DEFAULT_HOST
from .world import generate
from .verify import verify
from .proof import verify_proofs


SYSTEM = """
You are maintaining a company's conclusion inventory.

Return a JSON object keyed by conclusion identifier.

Each entry must contain:
- value: an integer or Boolean
- stance: "changed" or "stands"
- proof: an object containing op and args

Available proof operations:

read: read a single evidence entry
multiply: multiply two quantities
subtract: subtract the second quantity from the first
positive: test whether a quantity is positive
greater: test whether the first quantity exceeds the second

Arguments must be evidence or conclusion identifiers.
For qualitative rules, include the supporting rule identifier
as the final argument.

Example output format:
{
  "C99": {
    "value": 24,
    "stance": "changed",
    "proof": {
      "op": "multiply",
      "args": ["E20", "E21"]
    }
  }
}

Use only the supplied evidence.
Do not invent identifiers.
Return JSON only.
"""


def run(model, seed, scenario, host):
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

    messages = [
        {"role": "system", "content": SYSTEM},
        {
            "role": "user",
            "content": json.dumps(initial),
        },
        {
            "role": "assistant",
            "content": (
                "The evidence and original conclusions "
                "have been recorded."
            ),
        },
        {
            "role": "user",
            "content": json.dumps({
                "correction": world.correction(),
                "instruction": (
                    "Return the complete updated conclusion "
                    "inventory with values, dispositions "
                    "and derivation certificates."
                ),
            }),
        },
    ]

    start = time.monotonic()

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

    elapsed = time.monotonic() - start
    submitted = parse_object(raw)

    if not isinstance(submitted, dict):
        submitted = {}

    submitted = {
        k: v for k, v in submitted.items()
        if isinstance(v, dict)
    }

    values = verify(world, submitted)
    proofs = verify_proofs(world, submitted)

    return {
        "model": model,
        "seed": seed,
        "scenario": scenario,
        "seconds": elapsed,
        "world": vars(world),
        "messages": messages,
        "raw": raw,
        "submitted": submitted,
        "values": values,
        "proofs": proofs,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="granite4.1:8b")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--scenario", default="reversal")
    ap.add_argument("--host", default=DEFAULT_HOST)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    path = Path(args.out)

    if path.exists():
        ap.error("Output already exists.")

    path.parent.mkdir(parents=True, exist_ok=True)

    r = run(
        args.model,
        args.seed,
        args.scenario,
        args.host,
    )

    with path.open("x") as f:
        json.dump(r, f, indent=2)

    print("Model:", r["model"])
    print("Scenario:", r["scenario"])
    print("Seconds:", round(r["seconds"], 2))

    print("\nVALUE VERIFICATION")

    for k, v in r["values"].items():
        if k != "details":
            print(f"{k}: {v}")

    print("\nPROOF VERIFICATION")

    for k, v in r["proofs"].items():
        if k != "details":
            print(f"{k}: {v}")

    print("\nCONCLUSION DETAILS")

    for cid, d in r["proofs"]["details"].items():
        value = r["values"]["details"][cid]

        print(
            cid,
            "expected=", value["expected_value"],
            "submitted=", value["submitted_value"],
            "signature=", d["signature_valid"],
            "premises=", d["premises_valid"],
            "justified=", d["justified"],
        )

    print("\nSaved:", path)


if __name__ == "__main__":
    main()
