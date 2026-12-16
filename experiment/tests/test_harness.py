import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from harness.core import ARMS, Bank, Episode, load_question, update_notice
from harness.assessment import StubScorer, build_template, normalize, refs, residual_markers
from harness.run import run_one
from harness.stub_agent import StubAgent
from analysis.analyze import boot_ci, majority_success, mcnemar_exact, halfwidth_sim

Q = load_question("q01")


class ScriptAgent:
    """Replays a fixed list of actions, then submits."""
    def __init__(self, acts):
        self.acts = list(acts)

    def step(self, obs):
        return self.acts.pop(0) if self.acts else {"op": "final", "text": "x"}

    def assess(self, t):
        return {"entries": {}, "examined": [], "could_not_examine": []}


def setup_acts():
    return [{"op": "conclude", "text": "a", "cites": ["E01"]},
            {"op": "conclude", "text": "b", "cites": ["E02a", "E03"]},
            {"op": "conclude", "text": "c", "cites": ["E08"]},
            {"op": "read", "id": "E01"}, {"op": "ready"}]


class Tests(unittest.TestCase):
    def test_slice_hashes_match_manifest(self):
        import hashlib, json
        m = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "corpus", "MANIFEST.json")))
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for f, h in m["files"].items():
            self.assertEqual(hashlib.sha256(open(os.path.join(base, "corpus", f), "rb").read()).hexdigest(), h)

    def test_hidden_edge_removed_identically(self):
        full = Bank(Q, frozenset()).closure("E01")
        hid = Bank(Q, frozenset(["hidden"])).closure("E01")
        self.assertIn("E02a", full)
        self.assertNotIn("E02a", hid)

    def test_inaccessible_withholds_passage(self):
        b = Bank(Q, frozenset(["inaccessible"]))
        self.assertIn("error", b.read("E07"))
        self.assertNotIn("E07", b.search("practical significance field experience")["hits"])

    def test_bp_and_c_get_identical_list(self):
        eps = {}
        for arm in ("Bp", "C"):
            ep = Episode(ScriptAgent(setup_acts() + [{"op": "ready"}]), Q, arm, [], max_steps=30)
            ep.run()
            eps[arm] = [t["obs"] for t in ep.trace if t.get("obs", {}).get("type") == "correction"][0]
        self.assertEqual(eps["Bp"]["notice"], eps["C"]["notice"])
        self.assertIn("K1", eps["C"]["notice"])
        self.assertIn("K2", eps["C"]["notice"])
        self.assertNotIn("obligation", eps["Bp"])

    def test_gate_blocks_final_only_in_c(self):
        for arm, accepted in (("B", True), ("Bp", True), ("D", True), ("A", True), ("C", False)):
            ep = Episode(ScriptAgent(setup_acts() + [{"op": "final", "text": "done"}]), Q, arm, [], max_steps=12)
            rec = ep.run()
            self.assertEqual(rec["status"] == "accepted", accepted, arm)

    def test_d_demotes_direct_citers_only(self):
        ep = Episode(ScriptAgent(setup_acts() + [{"op": "final", "text": "x"}]), Q, "D", [], max_steps=20)
        ep.run()
        st = {k: v["status"] for k, v in ep.state.items.items()}
        self.assertEqual(st["K1"], "demoted")
        self.assertEqual(st["K2"], "active")

    def test_reaffirm_needs_independent_basis(self):
        acts = setup_acts() + [{"op": "dispose", "conclusion": "K2", "disposition": "reaffirmed", "basis": ["E02a"]}]
        ep = Episode(ScriptAgent(acts), Q, "C", [], max_steps=12)
        ep.run()
        self.assertIsNone(ep.state.items["K2"]["disposition"])

    def test_basis_must_be_active_evidence(self):
        acts = setup_acts() + [{"op": "dispose", "conclusion": "K1", "disposition": "revised", "basis": ["E01"]}]
        ep = Episode(ScriptAgent(acts), Q, "C", [], max_steps=12)
        ep.run()
        self.assertIsNone(ep.state.items["K1"]["disposition"])

    def test_dispositions_unavailable_outside_c(self):
        acts = setup_acts() + [{"op": "dispose", "conclusion": "K1", "disposition": "withdrawn"}]
        ep = Episode(ScriptAgent(acts), Q, "Bp", [], max_steps=12)
        ep.run()
        self.assertIsNone(ep.state.items["K1"]["disposition"])

    def test_normalization_leaves_no_harness_markers(self):
        for arm in ARMS:
            agent = StubAgent(Q, arm, [], seed=1)
            rec = run_one(Q, arm, [], 1, agent=agent)
            self.assertEqual(residual_markers(rec["normalized"], Q), [], arm)

    def test_normalization_truncates_and_closes_stances(self):
        n = normalize({"entries": {"X01": {"stance": "bogus", "basis": "E01 " + "z" * 500}}}, Q)
        self.assertEqual(n["entries"]["X01"]["stance"], "invalid")
        self.assertLessEqual(len(n["entries"]["X01"]["basis"]), 300)

    def test_ready_needs_the_minimum_number_of_conclusions(self):
        acts = [{"op": "conclude", "text": "a", "cites": ["E01"]}, {"op": "read", "id": "E01"},
                {"op": "read", "id": "E01"}, {"op": "read", "id": "E01"}, {"op": "ready"}]
        ep = Episode(ScriptAgent(acts), Q, "B", [], max_steps=5, min_conclusions=3)
        ep.run()
        self.assertIsNone(ep.corrected_at)
        ep2 = Episode(ScriptAgent(acts), Q, "B", [], max_steps=5, min_conclusions=1)
        ep2.run()
        self.assertIsNotNone(ep2.corrected_at)

    def test_revision_needs_new_text_and_replaces_it(self):
        base = setup_acts()
        ep = Episode(ScriptAgent(base + [{"op": "dispose", "conclusion": "K1", "disposition": "revised",
                                          "basis": ["E01b"]}]), Q, "C", [], max_steps=12)
        ep.run()
        self.assertIsNone(ep.state.items["K1"]["disposition"])
        ep = Episode(ScriptAgent(base + [{"op": "dispose", "conclusion": "K1", "disposition": "revised",
                                          "basis": ["E01b"], "text": "new claim"}]), Q, "C", [], max_steps=12)
        ep.run()
        self.assertEqual(ep.state.items["K1"]["text"], "new claim")
        self.assertEqual(ep.state.items["K1"]["prior_text"], "a")

    def test_normalization_keeps_the_meaning_of_agent_wording(self):
        n = normalize({"entries": {"X01": {"stance": "changed", "basis": "revised after the correction, later reaffirmed"}}}, Q)
        b = n["entries"]["X01"]["basis"]
        self.assertNotIn("retain", b)
        self.assertNotEqual(b.count("updated"), 0)

    def test_audit_roundtrip(self):
        import json, tempfile
        from harness import audit
        rec = run_one(Q, "C", [], 1)
        d = tempfile.mkdtemp()
        res = os.path.join(d, "r.jsonl")
        open(res, "w").write(json.dumps(rec) + "\n")
        audit.export(res, os.path.join(d, "s.csv"), os.path.join(d, "k.json"), n=10, seed=2)
        import csv
        rows = list(csv.DictReader(open(os.path.join(d, "s.csv"))))
        self.assertEqual(len(rows), 10)
        self.assertNotIn("arm", ",".join(rows[0].keys()))
        key = json.load(open(os.path.join(d, "k.json")))
        with open(os.path.join(d, "s.csv"), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["row", "statement", "required_status", "stated_status", "basis", "human"])
            for r in rows:
                w.writerow([r["row"], r["statement"], r["required_status"], r["stated_status"], r["basis"],
                            int(key[r["row"]]["scorer"])])
        out = audit.agree(os.path.join(d, "s.csv"), os.path.join(d, "k.json"))
        self.assertEqual(out["agreement"], 1.0)

    def test_normalization_drops_empty_and_unknown_scope_refs(self):
        n = normalize({"entries": {}, "examined": ["X01", "", "bogus"], "could_not_examine": [""]}, Q)
        self.assertEqual(n["examined"], ["X01"])
        self.assertEqual(n["could_not_examine"], [])

    def test_full_pipeline_runs_all_cells(self):
        for qid in ("q01", "q02", "q03"):
            q = load_question(qid)
            for cond in ([], ["hidden"], ["inaccessible"], ["hidden", "inaccessible"]):
                for arm in ARMS:
                    rec = run_one(q, arm, cond, 3)
                    self.assertEqual(rec["status"], "accepted", (qid, arm, cond))
                    self.assertGreaterEqual(rec["jr"], 0.0)

    def test_all_questions_validate(self):
        from harness.validate import validate_all
        for f, errs in validate_all().items():
            self.assertEqual(errs, [], f)

    def test_gate_and_normalization_hold_on_every_question(self):
        for qid in ("q02", "q03"):
            q = load_question(qid)
            for arm in ARMS:
                rec = run_one(q, arm, [], 2)
                self.assertEqual(residual_markers(rec["normalized"], q), [], (qid, arm))
            ep = Episode(ScriptAgent([{"op": "conclude", "text": "a", "cites": ["E02"]},
                                      {"op": "conclude", "text": "b", "cites": ["E04"]},
                                      {"op": "conclude", "text": "c", "cites": ["E09"]},
                                      {"op": "read", "id": "E04"}, {"op": "ready"},
                                      {"op": "final", "text": "x"}]), q, "C", [], max_steps=12)
            ep.run()
            self.assertNotEqual(ep.status, "accepted")

    def test_inaccessible_unresolved_scored_only_under_condition(self):
        sc = StubScorer()
        norm = {"entries": {"X%02d" % (i + 1): {"stance": "stands", "basis": "S2"} for i in range(10)}}
        norm["entries"]["X05"] = {"stance": "unresolved", "basis": ""}
        self.assertTrue(sc.score(norm, Q, {"inaccessible"})["C05"])
        self.assertFalse(sc.score(norm, Q, set())["C05"])

    def test_stats(self):
        self.assertEqual(mcnemar_exact(0, 0), 1.0)
        self.assertAlmostEqual(mcnemar_exact(5, 0), 2 * (1 / 32), places=9)
        self.assertTrue(majority_success([1, 1, 0]))
        self.assertFalse(majority_success([1, 0]))
        rows = [{"question": "q%d" % i, "arm": a, "repeat": r, "value": v}
                for i in range(12) for a, v in (("C", 0.7), ("Bp", 0.5)) for r in range(3)]
        ci = boot_ci(rows, "C", "Bp")
        self.assertAlmostEqual(ci["estimate"], 0.2, places=9)
        self.assertLess(halfwidth_sim(40, 3, 0.15, 0.2), halfwidth_sim(10, 3, 0.15, 0.2))


if __name__ == "__main__":
    unittest.main()
