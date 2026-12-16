"""Multidimensional blinded assessment of corrective reasoning."""

import json

from .assessment import Scorer, refs
from .core import extract
from .llm import DEFAULT_HOST, chat, parse_object, stance_ok


DIMENSIONS = (
    "evidence_valid",
    "entailment_valid",
    "correction_propagated",
    "proposition_preserved",
)

RUBRIC = """
Evaluate the submitted assessment against the supplied evidence.

Distinguish the following properties:

evidence_valid:
    The justification relies on available, applicable evidence.
    Superseded evidence may be discussed historically but must
    not be treated as current support.

entailment_valid:
    The stated justification supports the submitted status
    and any revised conclusion. Merely mentioning relevant
    evidence is insufficient.

correction_propagated:
    The implications of the correction are incorporated into
    the reasoning wherever relevant. For unaffected claims,
    retaining the original conclusion is appropriate.

proposition_preserved:
    The response accurately identifies the original proposition,
    including its polarity, quantifiers, scope, numerical
    thresholds and relevant qualifications. A justified change
    to the proposition is not a preservation failure.

Evaluate each dimension independently.

Do not invent missing reasoning on behalf of the respondent.
Do not award credit merely because the expected status is given.
Do not reject a correct paraphrase merely because it differs
from the wording of the reference passage.

For an unresolved assessment, check whether the stated
obstruction genuinely prevents resolution.

Return exactly one JSON object containing four Boolean fields
and a concise explanation:

{
  "evidence_valid": true,
  "entailment_valid": true,
  "correction_propagated": true,
  "proposition_preserved": true,
  "reason": "Explanation of the assessment."
}
"""


class SemanticScorer(Scorer):

    def __init__(self, model, host=DEFAULT_HOST, client=chat):
        self.model = model
        self.host = host
        self.client = client
        self.calls = 0
        self.unparsed = 0
        self.details = {}

    def evidence_packet(self, q, condition):
        labels = refs(q)
        correction = q["correction"]

        withheld = set(
            q["inaccessible"]["withheld"]
        ) if "inaccessible" in condition else set()

        packet = []

        for eid, spec in q["evidence"].items():
            if eid in withheld:
                status = "inaccessible"
                passage = None
            else:
                status = (
                    "superseded"
                    if eid == correction["supersedes"]
                    else "active"
                )

                passage = extract(
                    spec["file"],
                    spec["lines"],
                    spec.get("from"),
                    spec.get("until"),
                )

            packet.append({
                "reference": labels[eid],
                "status": status,
                "passage": passage,
            })

        packet.append({
            "reference": labels[correction["new_id"]],
            "status": "active correction",
            "passage": correction["text"],
        })

        return packet

    def judge(self, c, entry, q, condition):
        expected = c["expected"]

        for cond in sorted(condition):
            expected = c.get(
                "condition_override", {}
            ).get(cond, expected)

        disposition = stance_ok(
            expected,
            entry["stance"],
        )

        labels = refs(q)

        payload = {
            "original_proposition": c["statement"],
            "expected_status": expected,
            "submitted_status": entry["stance"],
            "submitted_justification": entry["basis"],
            "reference_basis": [
                labels[b]
                for b in c["adequate_basis"]
                if b in labels
            ],
            "evidence": self.evidence_packet(q, condition),
        }

        messages = [
            {"role": "system", "content": RUBRIC},
            {
                "role": "user",
                "content": json.dumps(payload),
            },
        ]

        for attempt in range(2):
            self.calls += 1

            reply = self.client(
                self.host,
                self.model,
                messages,
                {
                    "temperature": 0,
                    "seed": 0,
                    "num_ctx": 16384,
                    "num_predict": 4096,
                },
            )

            obj = parse_object(reply)

            valid = (
                isinstance(obj, dict)
                and all(
                    isinstance(obj.get(k), bool)
                    for k in DIMENSIONS
                )
                and isinstance(obj.get("reason"), str)
            )

            if valid:
                result = {
                    k: obj[k] for k in DIMENSIONS
                }

                result["reason"] = obj["reason"]
                result["disposition_correct"] = disposition

                result["credit"] = (
                    disposition
                    and all(result[k] for k in DIMENSIONS)
                )

                return result

            self.unparsed += 1

            messages.append({
                "role": "user",
                "content": (
                    "Return valid JSON with all four "
                    "Boolean fields and the reason field."
                ),
            })

        raise RuntimeError(
            f"Invalid evaluator output for {c['id']}"
        )

    def score(self, norm, q, condition):
        self.details = {}
        scores = {}

        for i, c in enumerate(q["inventory"]):
            ref = "X%02d" % (i + 1)

            entry = norm["entries"].get(
                ref,
                {"stance": "invalid", "basis": ""},
            )

            result = self.judge(
                c, entry, q, condition
            )

            self.details[c["id"]] = result
            scores[c["id"]] = result["credit"]

        return scores

