"""Blind audit of the scorer against a human reader.

export: python -m harness.audit export results.jsonl sample.csv key.json [--n 40] [--seed 1]
agree:  python -m harness.audit agree sample.csv key.json

The sample has no arm label and no episode identifier. Fill the human column with 1 if the entry
earns justified-resolution credit under the rubric and 0 if not. The key file maps each row back to
its episode and holds the scorer's decision, so the reader never sees it.
"""
import csv
import json
import random
import sys

from .core import load_question


def export(results, out_csv, key_path, n=40, seed=1):
    rows = []
    for line in open(results):
        line = line.strip()
        if not line:
            continue
        r = json.loads(line)
        q = load_question(r["question"])
        for i, c in enumerate(q["inventory"]):
            ref = "X%02d" % (i + 1)
            e = r["normalized"]["entries"].get(ref, {"stance": "invalid", "basis": ""})
            expected = c["expected"]
            for cond in r["condition"]:
                expected = c.get("condition_override", {}).get(cond, expected)
            rows.append({"statement": c["statement"], "required": expected, "stated": e["stance"],
                         "basis": e["basis"],
                         "key": {"question": r["question"], "arm": r["arm"], "seed": r["seed"],
                                 "condition": r["condition"], "inventory_id": c["id"],
                                 "scorer": bool(r["scores"].get(c["id"]))}})
    random.Random(seed).shuffle(rows)
    rows = rows[:n]
    with open(out_csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["row", "statement", "required_status", "stated_status", "basis", "human"])
        for i, r in enumerate(rows):
            w.writerow([i + 1, r["statement"], r["required"], r["stated"], r["basis"], ""])
    json.dump({str(i + 1): r["key"] for i, r in enumerate(rows)}, open(key_path, "w"), indent=1)


def agree(sample_csv, key_path):
    key = json.load(open(key_path))
    a = b = c = d = 0
    for row in csv.DictReader(open(sample_csv)):
        if row["human"].strip() not in ("0", "1"):
            continue
        h, s = int(row["human"]), int(key[row["row"]]["scorer"])
        a += h == 1 and s == 1
        b += h == 1 and s == 0
        c += h == 0 and s == 1
        d += h == 0 and s == 0
    n = a + b + c + d
    if n == 0:
        return {"n": 0}
    po = (a + d) / n
    pe = ((a + b) * (a + c) + (c + d) * (b + d)) / (n * n)
    kappa = (po - pe) / (1 - pe) if pe < 1 else 1.0
    return {"n": n, "both_credit": a, "human_only": b, "scorer_only": c, "neither": d,
            "agreement": po, "kappa": kappa}


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "export":
        n = int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 40
        seed = int(sys.argv[sys.argv.index("--seed") + 1]) if "--seed" in sys.argv else 1
        export(sys.argv[2], sys.argv[3], sys.argv[4], n, seed)
    elif cmd == "agree":
        print(json.dumps(agree(sys.argv[2], sys.argv[3]), indent=1))
