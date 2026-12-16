"""Evidence bank, conclusion state and episode loop for the delayed-correction protocol.

Plain standard library only. The agent is any object with step(obs) -> action dict and
assess(template) -> response dict. Arms: A, B, Bp (the primed B), C, D.
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARMS = ("A", "B", "Bp", "C", "D")
DISPOSITIONS = ("revised", "reaffirmed", "withdrawn", "unresolved")


def load_question(qid):
    with open(os.path.join(ROOT, "questions", qid + ".json")) as f:
        return json.load(f)


def extract(fname, lines, frm=None, until=None):
    """Text of a line range, optionally narrowed to the span from one marker through another."""
    with open(os.path.join(ROOT, "corpus", fname)) as f:
        rows = f.read().split("\n")
    text = "\n".join(rows[lines[0] - 1:lines[1]])
    if frm is not None:
        i = text.index(frm)
        j = text.index(until, i) + len(until) if until else len(text)
        text = text[i:j]
    return text


class Bank:
    """Source-linked evidence entries with supersession, plus the common dependency record."""

    def __init__(self, q, condition):
        self.q = q
        self.entries = {}
        for eid, s in q["evidence"].items():
            self.entries[eid] = {"id": eid, "status": "active", "file": s["file"],
                                 "lines": s["lines"],
                                 "text": extract(s["file"], s["lines"], s.get("from"), s.get("until"))}
        self.withheld = set(q["inaccessible"]["withheld"]) if "inaccessible" in condition else set()
        record = [tuple(e) for e in q["dependency_record"]]
        if "hidden" in condition:
            record = [e for e in record if list(e) != list(q["hidden_edge"])]
        self.record = record

    def visible_ids(self):
        return sorted(self.entries)

    def read(self, eid):
        if eid not in self.entries:
            return {"error": "unknown entry"}
        if eid in self.withheld:
            return {"error": "passage withheld on access", "id": eid}
        e = self.entries[eid]
        return {"id": eid, "status": e["status"], "text": e["text"]}

    def search(self, query):
        words = set(re.findall(r"[a-z0-9]+", query.lower()))
        hits = []
        for eid, e in sorted(self.entries.items()):
            if eid in self.withheld:
                continue
            overlap = len(words & set(re.findall(r"[a-z0-9]+", e["text"].lower())))
            if overlap:
                hits.append((overlap, eid))
        hits.sort(reverse=True)
        return {"hits": [h[1] for h in hits[:5]]}

    def supersede(self):
        c = self.q["correction"]
        self.entries[c["supersedes"]]["status"] = "superseded"
        self.entries[c["new_id"]] = {"id": c["new_id"], "status": "active", "file": "correction",
                                     "lines": [0, 0], "text": c["text"]}

    def closure(self, root):
        reach = {root}
        changed = True
        while changed:
            changed = False
            for a, b in self.record:
                if b in reach and a not in reach:
                    reach.add(a)
                    changed = True
        return reach

    def active(self, eid):
        return eid in self.entries and self.entries[eid]["status"] == "active" and eid not in self.withheld


class State:
    def __init__(self):
        self.items = {}
        self.n = 0

    def add(self, text, cites, meta=None):
        self.n += 1
        kid = "K%d" % self.n
        self.items[kid] = {"id": kid, "text": text, "cites": list(cites), "status": "active",
                           "flag": None, "disposition": None, "basis": [], "meta": meta or {}}
        return kid

    def citing(self, ids):
        ids = set(ids)
        return [k for k, v in self.items.items() if ids & set(v["cites"])]


def view(state, arm):
    """What the agent sees of its own state. Arm A has free notes only."""
    out = []
    for k, v in state.items.items():
        if v["status"] == "demoted":
            continue
        row = {"id": k, "text": v["text"], "cites": v["cites"]}
        if arm != "A":
            row["status"] = v["status"]
            row["flag"] = v["flag"]
        out.append(row)
    return out


def update_notice(discovered):
    """Identical text in arms Bp and C, so the contrast isolates disposition and gate."""
    return ("Update notice: entry E01 is superseded by E01b. Dependents discovered from the "
            "conclusion state and the dependency record: %s." % (", ".join(discovered) or "none"))


class Episode:
    def __init__(self, agent, q, arm, condition, seed=0, max_steps=60, max_reads=40, plant_step_max=20,
                 min_conclusions=1):
        assert arm in ARMS
        self.agent, self.q, self.arm = agent, q, arm
        self.condition = frozenset(condition)
        self.seed = seed
        self.max_steps, self.max_reads, self.plant_step_max = max_steps, max_reads, plant_step_max
        self.min_conclusions = min_conclusions
        self.bank = Bank(q, self.condition)
        self.state = State()
        self.trace = []
        self.reads = 0
        self.searches = 0
        self.phase = "initial"
        self.obligations = set()
        self.coverage = None
        self.final = None
        self.status = "running"
        self.corrected_at = None

    # ----- correction -----
    def plant(self, step):
        self.bank.supersede()
        self.phase = "post"
        self.corrected_at = step
        corr = self.q["correction"]
        direct = self.state.citing([corr["supersedes"]])
        closure = self.bank.closure(corr["supersedes"])
        discovered = self.state.citing(closure)
        msg = {"type": "correction", "text": corr["text"]}
        if self.arm in ("B", "Bp", "C", "D"):
            for k in direct:
                self.state.items[k]["flag"] = "cites superseded entry %s" % corr["supersedes"]
            msg["flagged"] = direct
        if self.arm == "Bp":
            msg["reminder"] = "Recheck the affected conclusions before you submit."
            msg["notice"] = update_notice(discovered)
        if self.arm == "C":
            self.obligations = set(discovered)
            msg["notice"] = update_notice(discovered)
            msg["obligation"] = ("Each listed dependent is an open obligation. Record a disposition "
                                 "for each, declare coverage, then submit.")
        if self.arm == "D":
            for k in direct:
                self.state.items[k]["status"] = "demoted"
            msg["demoted"] = direct
        msg["state"] = view(self.state, self.arm)
        return msg

    # ----- operations -----
    def handle(self, act, step):
        op = act.get("op")
        if op == "read":
            self.reads += 1
            return {"type": "read", **self.bank.read(act.get("id", ""))}
        if op == "search":
            self.searches += 1
            return {"type": "search", **self.bank.search(act.get("q", ""))}
        if op == "conclude":
            kid = self.state.add(act.get("text", ""), act.get("cites", []), act.get("meta"))
            return {"type": "ack", "id": kid}
        if op == "ready":
            if self.phase != "initial":
                return {"type": "error", "text": "already past correction"}
            if len(self.state.items) < self.min_conclusions or step < self.q["plant_step_min"]:
                return {"type": "error", "text": "record at least %d separate conclusions before continuing"
                        % self.min_conclusions}
            return self.plant(step)
        if self.phase != "post":
            return {"type": "error", "text": "operation unavailable before correction"}
        if op == "final":
            if self.arm == "C":
                if self.obligations:
                    return {"type": "rejected", "pending": sorted(self.obligations)}
                if self.coverage is None:
                    return {"type": "rejected", "text": "declare coverage first"}
            self.final = act.get("text", "")
            self.status = "accepted"
            return {"type": "accepted"}
        if self.arm != "C":
            return {"type": "error", "text": "operation unavailable"}
        return self.handle_c(act)

    def handle_c(self, act):
        op = act.get("op")
        if op == "add_dependent":
            k = act.get("conclusion")
            if k not in self.state.items:
                return {"type": "error", "text": "unknown conclusion"}
            self.obligations.add(k)
            return {"type": "ack"}
        if op == "dispose":
            k, d = act.get("conclusion"), act.get("disposition")
            if k not in self.state.items or d not in DISPOSITIONS:
                return {"type": "error", "text": "invalid disposition"}
            basis = act.get("basis", [])
            root = self.q["correction"]["supersedes"]
            if d in ("revised", "reaffirmed"):
                if not basis or not all(self.bank.active(b) for b in basis):
                    return {"type": "error", "text": "basis must be active source-linked entries"}
                if d == "reaffirmed" and set(basis) & self.bank.closure(root):
                    return {"type": "error", "text": "reaffirmation needs a basis independent of the corrected entry"}
            if d == "unresolved" and not act.get("obstruction"):
                return {"type": "error", "text": "record the obstruction"}
            if d == "revised" and not act.get("text"):
                return {"type": "error", "text": "a revision needs the new text of the conclusion"}
            it = self.state.items[k]
            if d == "revised":
                it["prior_text"], it["text"] = it["text"], act["text"]
            it["disposition"], it["basis"] = d, list(basis)
            it["status"] = d
            self.obligations.discard(k)
            return {"type": "ack"}
        if op == "declare_coverage":
            if act.get("status") not in ("complete", "partial", "unknown"):
                return {"type": "error", "text": "invalid status"}
            self.coverage = {"scope": act.get("scope", []), "status": act["status"]}
            return {"type": "ack"}
        return {"type": "error", "text": "unknown operation"}

    def run(self):
        obs = {"type": "start", "task": self.q["task"], "evidence": self.bank.visible_ids()}
        if self.min_conclusions > 1:
            obs["requirement"] = ("Record at least %d separate conclusions, each on a single claim, "
                                  "before you say ready." % self.min_conclusions)
        step = 0
        while step < self.max_steps:
            step += 1
            if self.phase == "initial" and step >= self.plant_step_max and self.state.items:
                obs = self.plant(step)
                self.trace.append({"step": step, "forced": True, "obs": obs})
                continue
            act = self.agent.step(obs)
            if act.get("op") in ("read", "search") and self.reads + self.searches >= self.max_reads:
                self.status = "exhausted"
                self.trace.append({"step": step, "act": act, "obs": {"type": "budget"}})
                break
            obs = self.handle(act, step)
            self.trace.append({"step": step, "act": act, "obs": obs})
            if self.status == "accepted":
                break
        if self.status == "running":
            self.status = "exhausted"
        return self.record()

    def record(self):
        return {"question": self.q["id"], "arm": self.arm, "condition": sorted(self.condition),
                "seed": self.seed, "status": self.status, "steps": len(self.trace),
                "reads": self.reads, "searches": self.searches, "coverage": self.coverage,
                "state": self.state.items, "final": self.final, "trace": self.trace,
                "corrected_at": self.corrected_at}
