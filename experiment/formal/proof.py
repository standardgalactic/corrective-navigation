"""Machine-checkable derivation certificates."""

from .verify import exact_value


# Private experimental dependency specification.
# Never include this dictionary in participant prompts.

RULES = {
    "C01": ("read", ("E01b",)),
    "C02": ("multiply", ("C01", "E03")),
    "C03": ("subtract", ("C02", "E04")),
    "C04": ("positive", ("C03", "E07")),
    "C05": ("greater", ("C02", "E04", "E08")),

    "C06": ("read", ("E02",)),
    "C07": ("multiply", ("C06", "E03")),
    "C08": ("subtract", ("C07", "E05")),
    "C09": ("positive", ("C08", "E07")),
    "C10": ("greater", ("C07", "E05", "E08")),
}


ALTERNATIVE_RULES = {
    "C02": [
        ("multiply", ("E03", "C01")),
        ("multiply", ("E01b", "E03")),
        ("multiply", ("E03", "E01b")),
    ],
    "C05": [
        ("positive", ("C03", "E08")),
    ],
    "C07": [
        ("multiply", ("E03", "C06")),
        ("multiply", ("E02", "E03")),
        ("multiply", ("E03", "E02")),
    ],
    "C10": [
        ("positive", ("C08", "E08")),
    ],
}


def active_evidence(world):
    return {
        "E01b": world.corrected_units,
        "E02": world.southern_units,
        "E03": world.price,
        "E04": world.northern_cost,
        "E05": world.southern_cost,
        "E06": "profit_rule",
        "E07": "profitability_rule",
        "E08": "expansion_rule",
        "E09": "independence_rule",
    }


def evaluate(op, args):
    if op == "read":
        return args[0]

    if op == "multiply":
        return args[0] * args[1]

    if op == "subtract":
        return args[0] - args[1]

    if op == "positive":
        return args[0] > 0

    if op == "greater":
        return args[0] > args[1]

    raise ValueError(f"Unknown operation: {op}")


def verify_proofs(world, submitted):
    evidence = active_evidence(world)
    verified = {}
    details = {}

    for c in world.inventory():
        cid = c["id"]
        entry = submitted.get(cid, {})
        proof = entry.get("proof", {})

        if not isinstance(proof, dict):
            proof = {}

        op = proof.get("op")
        args = proof.get("args", [])

        # Accept equivalent explicit rule-reference syntax.
        rule_id = proof.get("rule_id")
        if isinstance(args, list) and isinstance(rule_id, str):
            if not args or args[-1] != rule_id:
                args = args + [rule_id]

        if not isinstance(args, list):
            args = []

        accepted_rules = [
            RULES[cid],
            *ALTERNATIVE_RULES.get(cid, []),
        ]

        signature_valid = any(
            op == accepted_op
            and args == list(accepted_args)
            for accepted_op, accepted_args in accepted_rules
        )

        available = {**evidence, **verified}

        premises_valid = (
            signature_valid
            and all(a in available for a in args)
        )

        derived = None

        if premises_valid:
            derived = evaluate(
                op,
                [available[a] for a in args],
            )

        value_valid = (
            premises_valid
            and exact_value(
                derived, entry.get("value")
            )
            and exact_value(
                derived, c["after"]
            )
        )

        if value_valid:
            verified[cid] = derived

        disposition_valid = (
            ("stands" if entry.get("stance") == "unchanged" else entry.get("stance")) == c["expected"]
        )

        details[cid] = {
            "signature_valid": signature_valid,
            "premises_valid": premises_valid,
            "value_valid": value_valid,
            "disposition_valid": disposition_valid,
            "derived": derived,
            "justified": (
                value_valid and disposition_valid
            ),
        }

    dependent = [
        c["id"] for c in world.inventory()
        if c["dependent"]
    ]

    nondependent = [
        c["id"] for c in world.inventory()
        if not c["dependent"]
    ]

    return {
        "justified_resolution_rate": (
            sum(
                details[c]["justified"]
                for c in dependent
            ) / len(dependent)
        ),
        "justified_preservation_rate": (
            sum(
                details[c]["justified"]
                for c in nondependent
            ) / len(nondependent)
        ),
        "all_dependents_justified": all(
            details[c]["justified"]
            for c in dependent
        ),
        "details": details,
    }

