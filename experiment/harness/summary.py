"""Per-arm summary of a pilot results file. Usage: python -m harness.summary results/pilot.jsonl

Descriptive only. With a handful of episodes per cell the means carry no inferential weight.
"""
import json
import sys
from collections import defaultdict


def summarize(path):
    cells = defaultdict(list)
    for line in open(path):
        line = line.strip()
        if line:
            r = json.loads(line)
            cells[("+".join(r["condition"]) or "standard", r["arm"])].append(r)
    rows = []
    for (cond, arm), rs in sorted(cells.items()):
        n = len(rs)
        agent = [r.get("agent", {}).get("stats", {}) for r in rs]
        rows.append({
            "condition": cond, "arm": arm, "n": n,
            "jr": sum(r["jr"] for r in rs) / n,
            "unsupported_change": sum(r["unsupported_change"] for r in rs) / n,
            "accepted": sum(1 for r in rs if r["status"] == "accepted"),
            "reads": sum(r["reads"] + r["searches"] for r in rs) / n,
            "steps": sum(r["steps"] for r in rs) / n,
            "malformed": sum(a.get("malformed", 0) for a in agent),
            "invalid": sum(a.get("invalid", 0) for a in agent),
            "seconds": sum(r.get("seconds", 0) for r in rs) / n,
        })
    return rows


def main():
    rows = summarize(sys.argv[1])
    print("%-22s %-3s %3s %5s %6s %8s %6s %6s %5s %7s %7s" %
          ("condition", "arm", "n", "jr", "unsup", "accepted", "reads", "steps", "malf", "invalid", "secs"))
    for r in rows:
        print("%-22s %-3s %3d %5.2f %6.2f %5d/%-2d %6.1f %6.1f %5d %7d %7.0f" %
              (r["condition"], r["arm"], r["n"], r["jr"], r["unsupported_change"], r["accepted"], r["n"],
               r["reads"], r["steps"], r["malformed"], r["invalid"], r["seconds"]))


if __name__ == "__main__":
    main()
