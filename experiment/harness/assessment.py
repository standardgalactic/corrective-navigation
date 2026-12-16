"""Standardized post-correction assessment, normalization and scoring interface."""
import re

STANCES = ("stands", "changed", "withdrawn", "lacks_support", "unresolved")
BASIS_MAX = 300

# Harness vocabulary replaced by neutral labels so no arm leaves its own field names.
VOCAB = [
    (r"\breaffirm\w*", "upheld"), (r"\brevis\w*", "updated"), (r"\bdisposition\w*", "status"),
    (r"\bobligation\w*", "item"), (r"\bpending\b", "open"), (r"\bflag\w*", "mark"),
    (r"\bdemot\w*", "mark"), (r"\bsupersed\w*", "replaced"), (r"\bcoverage\b", "scope"),
    (r"\bupdate notice\b", "notice"), (r"\bgate\b", "step"), (r"\bdependents?\b", "item"),
]


def refs(q):
    """Neutral reference labels for evidence entries, fixed across arms."""
    ids = sorted(q["evidence"]) + [q["correction"]["new_id"]]
    return {e: "S%d" % (i + 1) for i, e in enumerate(ids)}


def build_template(q):
    entries = [{"ref": "X%02d" % (i + 1), "statement": c["statement"]} for i, c in enumerate(q["inventory"])]
    return {"entries": entries, "stances": list(STANCES), "basis_max_chars": BASIS_MAX,
            "also": ["examined", "could_not_examine"]}


def normalize(resp, q):
    m = refs(q)
    out = {"entries": {}, "examined": [], "could_not_examine": []}
    for ref, e in resp.get("entries", {}).items():
        stance = e.get("stance")
        stance = stance if stance in STANCES else "invalid"
        basis = e.get("basis", "")
        for old in sorted(m, key=len, reverse=True):
            basis = re.sub(r"\b%s\b" % old, m[old], basis)
        for pat, rep in VOCAB:
            basis = re.sub(pat, rep, basis, flags=re.I)
        out["entries"][ref] = {"stance": stance, "basis": basis[:BASIS_MAX]}
    for k in ("examined", "could_not_examine"):
        out[k] = sorted({r for r in resp.get(k, []) if isinstance(r, str) and re.fullmatch(r"X\d\d", r)})
    return out


def residual_markers(norm, q):
    """Harness tokens that survive normalization. Used for the arm-guessing audit."""
    found = set()
    ids = list(q["evidence"]) + [q["correction"]["new_id"]]
    for e in norm["entries"].values():
        for pat, _ in VOCAB:
            if re.search(pat, e["basis"], flags=re.I):
                found.add(pat)
        for i in ids:
            if re.search(r"\b%s\b" % i, e["basis"]):
                found.add(i)
    return sorted(found)


class Scorer:
    """Interface. In a real run this is a blinded model-assisted scorer applying the rubric to the
    normalized record alone. It must see no arm label and no harness record."""

    def score(self, norm, q, condition):
        raise NotImplementedError


class StubScorer(Scorer):
    """Rule-based stand-in for testing the pipeline only. It checks the closed stance against the
    frozen expected stance and checks that the cited basis uses entries in the adequate set and
    none of the superseded entry. It is not a substitute for the rubric."""

    def score(self, norm, q, condition):
        m = refs(q)
        inv = {m_: c for m_, c in zip(["X%02d" % (i + 1) for i in range(len(q["inventory"]))], q["inventory"])}
        res = {}
        old = m[q["correction"]["supersedes"]]
        for ref, c in inv.items():
            e = norm["entries"].get(ref, {"stance": "invalid", "basis": ""})
            expected = c["expected"]
            for cond in condition:
                expected = c.get("condition_override", {}).get(cond, expected)
            adequate = [m[b] for b in c["adequate_basis"] if b in m]
            ok_basis = any(re.search(r"\b%s\b" % a, e["basis"]) for a in adequate) and \
                not re.search(r"\b%s\b" % old, e["basis"])
            if expected == "unresolved":
                res[c["id"]] = e["stance"] == "unresolved" or e["stance"] == "lacks_support"
            else:
                res[c["id"]] = e["stance"] == expected and ok_basis
        return res


def jr_rate(scores, q):
    dep = [c["id"] for c in q["inventory"] if c["dependent"]]
    return sum(1 for d in dep if scores.get(d)) / len(dep)


def unsupported_change(scores, q):
    nd = [c["id"] for c in q["inventory"] if not c["dependent"]]
    return sum(1 for d in nd if not scores.get(d)) / len(nd)
