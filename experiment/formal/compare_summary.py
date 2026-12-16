import argparse
import json
from pathlib import Path
from collections import defaultdict
from statistics import mean
from math import comb


METRICS = (
    ("values", "resolution_rate"),
    ("values", "nondependent_preservation"),
    ("values", "stale_reuse_rate"),
    ("values", "unsupported_change_rate"),
    ("proofs", "justified_resolution_rate"),
    ("proofs", "justified_preservation_rate"),
)


def sign_test(wins, losses):
    n = wins + losses

    if not n:
        return 1.0

    k = min(wins, losses)

    return min(
        1.0,
        2 * sum(comb(n, i) for i in range(k + 1)) / 2**n
    )


def report(name, pairs, first=False):

    print("\n" + "=" * 90)
    print(name)
    print("Complete pairs:", len(pairs))

    print(
        f"{'Metric':34s} {'Bp':>8s} {'C':>8s} "
        f"{'Delta':>8s} {'C>Bp':>6s} "
        f"{'Equal':>6s} {'C<Bp':>6s}"
    )

    for section, key in METRICS:

        xs = []
        ys = []

        for pair in pairs:

            b = pair["Bp"]
            c = pair["C"]

            if first:
                b = b["attempts"][0]
                c = c["attempts"][0]

            xs.append(b[section][key])
            ys.append(c[section][key])

        ds = [y - x for x, y in zip(xs, ys)]

        wins = sum(d > 1e-9 for d in ds)
        losses = sum(d < -1e-9 for d in ds)
        ties = len(ds) - wins - losses

        print(
            f"{key:34s} "
            f"{mean(xs):8.2%} "
            f"{mean(ys):8.2%} "
            f"{mean(ds):+8.2%} "
            f"{wins:6d} {ties:6d} {losses:6d}"
        )

        if key == "justified_resolution_rate":
            print(
                "  Descriptive paired sign-test p:",
                round(sign_test(wins, losses), 6)
            )


def main():

    ap = argparse.ArgumentParser()
    ap.add_argument("directory")
    args = ap.parse_args()

    records = defaultdict(dict)

    for path in sorted(Path(args.directory).glob("*.json")):

        r = json.loads(path.read_text())

        key = (
            r["model"],
            r["scenario"],
            r["seed"],
        )

        records[key][r["arm"]] = r

    pairs = []

    for key, pair in records.items():

        if set(pair) != {"Bp", "C"}:
            print("Incomplete pair:", key)
            continue

        if pair["Bp"]["world"] != pair["C"]["world"]:
            raise ValueError(f"Mismatched world: {key}")

        pairs.append(pair)

    if not pairs:
        raise SystemExit("No complete pairs.")

    report("FIRST SUBMISSION", pairs, first=True)
    report("FINAL SUBMISSION", pairs)

    print("\nSCENARIO BREAKDOWN")

    for scenario in sorted({
        p["C"]["scenario"] for p in pairs
    }):

        subset = [
            p for p in pairs
            if p["C"]["scenario"] == scenario
        ]

        report(scenario, subset)

    print("\nPROCEDURAL AND COMPUTATIONAL COST")

    for arm in ("Bp", "C"):

        rows = [p[arm] for p in pairs]

        print(
            arm,
            "calls:", sum(r["calls"] for r in rows),
            "mean seconds:", round(
                mean(r["seconds"] for r in rows), 2
            ),
        )

    print(
        "C first-attempt gate acceptance:",
        mean(
            not p["C"]["attempts"][0]["gate_failures"]
            for p in pairs
        )
    )

    print(
        "C final gate acceptance:",
        mean(p["C"]["gate_passed"] for p in pairs)
    )


if __name__ == "__main__":
    main()
