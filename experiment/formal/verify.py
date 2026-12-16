"""Deterministic verification of submitted conclusion values."""

from collections import Counter


def exact_value(actual, expected):
    # Python otherwise treats True and 1 as equal.
    return (
        type(actual) is type(expected)
        and actual == expected
    )


def verify(world, submitted):
    inventory = world.inventory()
    details = {}

    for c in inventory:
        cid = c["id"]
        entry = submitted.get(cid, {})

        value = entry.get("value")
        stance = entry.get("stance")
        if stance == "unchanged":
            stance = "stands"

        value_correct = exact_value(
            value,
            c["after"],
        )

        stance_correct = stance == c["expected"]

        stale_reuse = (
            c["before"] != c["after"]
            and exact_value(value, c["before"])
        )

        unsupported_change = (
            not c["dependent"]
            and (
                stance == "changed"
                or (
                    "value" in entry
                    and not exact_value(
                        value, c["before"]
                    )
                )
            )
        )

        details[cid] = {
            "stratum": c["stratum"],
            "dependent": c["dependent"],
            "expected_value": c["after"],
            "submitted_value": value,
            "value_correct": value_correct,
            "stance_correct": stance_correct,
            "stale_reuse": stale_reuse,
            "unsupported_change": unsupported_change,
            "missing": cid not in submitted,
            "credit": value_correct and stance_correct,
        }

    dep = [
        d for d in details.values()
        if d["dependent"]
    ]

    nondep = [
        d for d in details.values()
        if not d["dependent"]
    ]

    strata = {}

    for name in ("A", "B", "C", "D"):
        rows = [
            d for d in details.values()
            if d["stratum"] == name
        ]

        strata[name] = (
            sum(d["credit"] for d in rows)
            / len(rows)
        )

    return {
        "resolution_rate": (
            sum(d["credit"] for d in dep)
            / len(dep)
        ),
        "nondependent_preservation": (
            sum(d["credit"] for d in nondep)
            / len(nondep)
        ),
        "stale_reuse_rate": (
            sum(d["stale_reuse"] for d in dep)
            / len(dep)
        ),
        "unsupported_change_rate": (
            sum(
                d["unsupported_change"]
                for d in nondep
            )
            / len(nondep)
        ),
        "all_dependents_resolved": all(
            d["credit"] for d in dep
        ),
        "strata": strata,
        "details": details,
    }


if __name__ == "__main__":
    import json
    from .world import generate

    world = generate(42)

    correct = {
        c["id"]: {
            "value": c["after"],
            "stance": c["expected"],
        }
        for c in world.inventory()
    }

    stale = {
        c["id"]: {
            "value": c["before"],
            "stance": "stands",
        }
        for c in world.inventory()
    }

    for name, submission in (
        ("CORRECT", correct),
        ("STALE", stale),
    ):
        result = verify(world, submission)
        result.pop("details")

        print(name)
        print(json.dumps(result, indent=2))

