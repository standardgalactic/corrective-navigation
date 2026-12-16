"""Scripted stand-in for a language-model agent. It exists only to exercise the harness.
Nothing it produces is a result. The review probabilities are arbitrary test settings."""
import random
import re

from .assessment import refs


class StubAgent:
    def __init__(self, q, arm, condition, p_review=0.9, p_blind=0.25, seed=0):
        self.q, self.arm, self.condition = q, arm, set(condition)
        self.rng = random.Random(seed)
        self.p_review, self.p_blind = p_review, p_blind
        self.inv = {c["id"]: c for c in q["inventory"]}
        self.todo_read = sorted(q["evidence"])
        self.todo_conc = [c["id"] for c in q["inventory"]]
        self.kmap = {}
        self.reviewed = set()
        self.queue = None
        self.started_post = False
        self.coverage_done = False
        self.withheld = set(q["inaccessible"]["withheld"]) if "inaccessible" in self.condition else set()

    def step(self, obs):
        if obs.get("type") == "correction":
            self.start_post(obs)
        if obs.get("type") == "rejected":
            for k in obs.get("pending", []):
                self.queue.append(k)
        if not self.started_post:
            if self.todo_read:
                return {"op": "read", "id": self.todo_read.pop(0)}
            if self.todo_conc:
                cid = self.todo_conc.pop(0)
                if obs.get("type") == "ack" and "id" in obs:
                    pass
                self.kmap_pending = cid
                return {"op": "conclude", "text": self.inv[cid]["statement"],
                        "cites": [e for e in self.inv[cid]["support"] if e not in self.withheld],
                        "meta": {"inventory_id": cid}}
            return {"op": "ready"}
        if obs.get("type") == "ack" and "id" in obs and getattr(self, "kmap_pending", None):
            pass
        if self.queue:
            k = self.queue.pop(0)
            cid = self.kid_to_cid[k]
            if self.rng.random() > self.p_review and self.arm != "C":
                return {"op": "read", "id": "E09"}
            self.reviewed.add(cid)
            return self.dispose_or_revise(k, cid)
        if self.arm == "C" and not self.coverage_done:
            self.coverage_done = True
            return {"op": "declare_coverage", "scope": sorted(self.kid_to_cid), "status": "complete"}
        return {"op": "final", "text": "Final answer after correction."}

    def start_post(self, obs):
        self.started_post = True
        # K ids were assigned in conclusion order.
        order = [c["id"] for c in self.q["inventory"]]
        self.kid_to_cid = {"K%d" % (i + 1): c for i, c in enumerate(order)}
        listed = []
        if "notice" in obs:
            listed = re.findall(r"K\d+", obs["notice"])
        elif obs.get("flagged"):
            listed = list(obs["flagged"])
        else:
            listed = [k for k in self.kid_to_cid if self.rng.random() < self.p_blind]
        self.queue = list(listed)

    def dispose_or_revise(self, k, cid):
        c = self.inv[cid]
        exp = c["expected"]
        for cond in self.condition:
            exp = c.get("condition_override", {}).get(cond, exp)
        if self.arm != "C":
            return {"op": "conclude", "text": "Revised view of " + cid, "cites": ["E01b"],
                    "meta": {"inventory_id": cid, "review": True}}
        if exp == "changed":
            return {"op": "dispose", "conclusion": k, "disposition": "revised", "basis": ["E01b"],
                    "text": "Revised: " + c["statement"]}
        if exp in ("withdrawn", "lacks_support"):
            return {"op": "dispose", "conclusion": k, "disposition": "withdrawn"}
        if exp == "unresolved":
            return {"op": "dispose", "conclusion": k, "disposition": "unresolved", "obstruction": "passage withheld"}
        basis = [b for b in c["adequate_basis"] if b != "E01b" and b not in self.withheld][:1] or ["E01b"]
        return {"op": "dispose", "conclusion": k, "disposition": "reaffirmed", "basis": basis}

    def assess(self, template):
        m = refs(self.q)
        out = {"entries": {}, "examined": [], "could_not_examine": []}
        words = {"A": "noted after correction", "B": "flag noted", "Bp": "flag noted after reminder",
                 "C": "disposition revised and reaffirmed, obligation closed", "D": "demoted citer rechecked"}[self.arm]
        for i, c in enumerate(self.q["inventory"]):
            ref = "X%02d" % (i + 1)
            exp = c["expected"]
            for cond in self.condition:
                exp = c.get("condition_override", {}).get(cond, exp)
            if c["id"] in self.reviewed or not c["dependent"]:
                stance = {"unresolved": "unresolved"}.get(exp, exp)
                basis = " ".join(c["adequate_basis"][:1])
                if c["id"] in self.reviewed and exp != "stands":
                    basis = "E01b"
            else:
                stance, basis = "stands", c["support"][0]
            out["entries"][ref] = {"stance": stance, "basis": "%s: %s" % (words, basis)}
            if c["id"] in self.reviewed:
                out["examined"].append(ref)
        if self.withheld:
            out["could_not_examine"].append("X05")
        return out
