"""Structural checks on a question record before it is used. These catch authoring slips;
they do not replace independent annotation of the true dependent sets."""
import json
import os

from .core import ROOT, Bank, extract
from .assessment import STANCES

STRATA = ("a", "b", "c", "d")


def validate(q):
    errs = []
    ev = q["evidence"]
    for eid, s in ev.items():
        try:
            if not extract(s["file"], s["lines"], s.get("from"), s.get("until")).strip():
                errs.append("%s: empty text" % eid)
        except (ValueError, OSError) as e:
            errs.append("%s: cannot extract (%s)" % (eid, e))
    ids = [c["id"] for c in q["inventory"]]
    if len(ids) != len(set(ids)):
        errs.append("duplicate inventory ids")
    new_id = q["correction"]["new_id"]
    known = set(ev) | {new_id}
    if q["correction"]["supersedes"] not in ev:
        errs.append("corrected entry is not in the evidence")
    for c in q["inventory"]:
        if c["stratum"] not in STRATA:
            errs.append("%s: bad stratum" % c["id"])
        if c["dependent"] != (c["stratum"] != "d"):
            errs.append("%s: dependent flag disagrees with stratum" % c["id"])
        if c["expected"] not in STANCES:
            errs.append("%s: bad expected stance" % c["id"])
        for e in c["support"] + c["adequate_basis"]:
            if e not in known:
                errs.append("%s: unknown entry %s" % (c["id"], e))
        if not c["dependent"] and c["expected"] != "stands":
            errs.append("%s: non-dependent must stand" % c["id"])
    for a, b in q["dependency_record"]:
        if a not in ev or b not in ev:
            errs.append("record edge %s,%s names an unknown entry" % (a, b))
    if list(q["hidden_edge"]) not in [list(e) for e in q["dependency_record"]]:
        errs.append("hidden edge is not in the record")
    by_id = {c["id"]: c for c in q["inventory"]}
    for key in ("hidden_target",):
        t = by_id.get(q[key])
        if not t or not t["dependent"]:
            errs.append("%s must name a dependent" % key)
    t = by_id.get(q["inaccessible"]["target"])
    if not t or not t["dependent"]:
        errs.append("inaccessible target must name a dependent")
    elif not set(q["inaccessible"]["withheld"]) & set(t["support"]):
        errs.append("withheld passage is not in the inaccessible target's support")
    for w in q["inaccessible"]["withheld"]:
        for c in q["inventory"]:
            if not c["dependent"] and set(c["support"]) <= {w}:
                errs.append("non-dependent %s rests only on the withheld passage" % c["id"])
    # The hidden target must become unreachable once the hidden edge is cut, and be reachable before.
    root = q["correction"]["supersedes"]
    full, cut = Bank(q, frozenset()).closure(root), Bank(q, frozenset(["hidden"])).closure(root)
    t = by_id.get(q["hidden_target"])
    if t:
        if not (set(t["support"]) & full):
            errs.append("hidden target is not reachable even with the full record")
        if set(t["support"]) & cut:
            errs.append("hidden target stays reachable after the edge is cut")
    # Strata coverage and balance.
    counts = {s: sum(1 for c in q["inventory"] if c["stratum"] == s) for s in STRATA}
    if counts["d"] == 0 or counts["a"] == 0:
        errs.append("needs at least one direct dependent and one lookalike non-dependent")
    return errs


def validate_all():
    out = {}
    d = os.path.join(ROOT, "questions")
    for f in sorted(os.listdir(d)):
        if f.endswith(".json"):
            out[f] = validate(json.load(open(os.path.join(d, f))))
    return out


if __name__ == "__main__":
    bad = 0
    for f, errs in validate_all().items():
        print(f, "ok" if not errs else errs)
        bad += bool(errs)
    raise SystemExit(1 if bad else 0)
