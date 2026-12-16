import argparse
import json
from pathlib import Path
from collections import defaultdict
from statistics import mean


def metrics(r):
    values = r["values"]
    proofs = r.get("proofs_rescored", r["proofs"])

    v = values["details"]
    p = proofs["details"]

    executable = [
        d for d in p.values()
        if d["premises_valid"]
    ]

    return {
        "value_accuracy": mean(
            d["value_correct"] for d in v.values()
        ),
        "disposition_accuracy": mean(
            d["stance_correct"] for d in v.values()
        ),
        "signature_accuracy": mean(
            d["signature_valid"] for d in p.values()
        ),
        "executable_fraction": len(executable) / len(p),
        "execution_agreement": (
            mean(d["value_valid"] for d in executable)
            if executable else None
        ),
        "resolution": values["resolution_rate"],
        "preservation": values["nondependent_preservation"],
        "justified_resolution": proofs["justified_resolution_rate"],
        "justified_preservation": proofs["justified_preservation_rate"],
        "stale_values": values["stale_reuse_rate"],
        "unsupported_change": values["unsupported_change_rate"],
        "seconds": r["seconds"],
    }


def report(name, rows):
    print("\n" + "=" * 60)
    print(name)
    print("Episodes:", len(rows))

    for key in rows[0]:
        vals = [
            r[key] for r in rows
            if r[key] is not None
        ]

        if not vals:
            print(f"{key:30s} N/A")
        elif key == "seconds":
            print(f"{key:30s} {mean(vals):.2f}")
        else:
            print(f"{key:30s} {mean(vals):.2%}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("directory")
    args = ap.parse_args()

    groups = defaultdict(list)
    all_rows = []

    for path in sorted(Path(args.directory).glob("*.json")):
        r = json.loads(path.read_text())
        row = metrics(r)
        groups[r["scenario"]].append(row)
        all_rows.append(row)

    if not all_rows:
        raise SystemExit("No results found.")

    for scenario, rows in sorted(groups.items()):
        report(scenario, rows)

    report("ALL SCENARIOS", all_rows)

    print("\nTotal inference time:",
          round(sum(r["seconds"] for r in all_rows), 2),
          "seconds")


if __name__ == "__main__":
    main()
