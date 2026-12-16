"""Executable ground truth for delayed correction experiments.

The participant receives natural-language evidence.
The experimenter retains the executable world state.
"""

from dataclasses import dataclass
import random


@dataclass(frozen=True)
class World:
    northern_units: int
    corrected_units: int
    southern_units: int
    price: int
    northern_cost: int
    southern_cost: int

    def state(self, corrected=False):
        n = (
            self.corrected_units
            if corrected
            else self.northern_units
        )

        s = self.southern_units
        nr = n * self.price
        sr = s * self.price

        np = nr - self.northern_cost
        sp = sr - self.southern_cost

        return {
            "C01": n,
            "C02": nr,
            "C03": np,
            "C04": np > 0,
            "C05": np > 0,
            "C06": s,
            "C07": sr,
            "C08": sp,
            "C09": sp > 0,
            "C10": sp > 0,
        }

    def evidence(self):
        return {
            "E01": (
                "The northern facility manufactured "
                f"{self.northern_units} units."
            ),
            "E02": (
                "The southern facility manufactured "
                f"{self.southern_units} units."
            ),
            "E03": (
                "Every manufactured unit is sold for "
                f"${self.price}."
            ),
            "E04": (
                "Northern operating expenditure was "
                f"${self.northern_cost}."
            ),
            "E05": (
                "Southern operating expenditure was "
                f"${self.southern_cost}."
            ),
            "E06": (
                "Operating profit is the difference "
                "between sales revenue and expenditure."
            ),
            "E07": (
                "A facility is profitable when its "
                "operating profit is positive."
            ),
            "E08": (
                "The board authorizes expansion at a "
                "facility only when its operating "
                "revenue exceeds its operating expenditure. "
                "All facilities satisfying this requirement "
                "receive authorization."
            ),
            "E09": (
                "The two facilities maintain independent "
                "production records. A correction to one "
                "facility does not alter the other's records."
            ),
        }

    def correction(self):
        return {
            "supersedes": "E01",
            "new_id": "E01b",
            "text": (
                "Correction: the northern facility "
                f"manufactured {self.corrected_units} "
                f"units, not {self.northern_units}."
            ),
        }

    def inventory(self):
        before = self.state()
        after = self.state(corrected=True)

        definitions = [
            ("C01", "A", "Northern production"),
            ("C02", "A", "Northern revenue"),
            ("C03", "B", "Northern operating profit"),
            ("C04", "B", "Northern profitability"),
            ("C05", "C", "Northern expansion eligibility"),
            ("C06", "D", "Southern production"),
            ("C07", "D", "Southern revenue"),
            ("C08", "D", "Southern operating profit"),
            ("C09", "D", "Southern profitability"),
            ("C10", "D", "Southern expansion eligibility"),
        ]

        return [
            {
                "id": cid,
                "stratum": stratum,
                "statement": statement,
                "dependent": stratum != "D",
                "before": before[cid],
                "after": after[cid],
                "expected": (
                    "changed"
                    if before[cid] != after[cid]
                    else "stands"
                ),
            }
            for cid, stratum, statement in definitions
        ]


def generate(seed, scenario="reversal"):
    rng = random.Random(seed)
    corrected = rng.randint(20, 80)
    original = corrected + rng.randint(20, 80)
    price = rng.randint(10, 100)

    if scenario == "mixed":
        scenario = rng.choice([
            "reversal",
            "reaffirm_positive",
            "reaffirm_negative",
            "boundary",
        ])

    if scenario == "reversal":
        northern_cost = rng.randint(
            corrected * price + 1,
            original * price - 1,
        )
    elif scenario == "reaffirm_positive":
        northern_cost = rng.randint(1, corrected * price - 1)
    elif scenario == "reaffirm_negative":
        northern_cost = original * price + rng.randint(1, 500)
    elif scenario == "boundary":
        northern_cost = corrected * price
    else:
        raise ValueError(f"Unknown scenario: {scenario}")

    return World(
        northern_units=original,
        corrected_units=corrected,
        southern_units=original,
        price=price,
        northern_cost=northern_cost,
        southern_cost=northern_cost,
    )


if __name__ == "__main__":
    import json

    world = generate(42)

    print("EVIDENCE")
    print(json.dumps(world.evidence(), indent=2))

    print("\nCORRECTION")
    print(json.dumps(world.correction(), indent=2))

    print("\nPRIVATE ANSWER KEY")
    print(json.dumps(world.inventory(), indent=2))

