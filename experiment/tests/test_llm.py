import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from harness.assessment import build_template
from harness.core import load_question
from harness.llm import LLMAgent, LLMScorer, chat, parse_object, stance_ok, system_prompt

Q = load_question("q01")


class Fake:
    """Client stand-in: replays replies and records what it was sent."""
    def __init__(self, replies):
        self.replies, self.sent = list(replies), []

    def __call__(self, host, model, messages, options=None, fmt="json", timeout=600):
        self.sent.append({"model": model, "messages": messages, "options": options})
        return self.replies.pop(0)


class Tests(unittest.TestCase):
    def test_parse_object(self):
        self.assertEqual(parse_object('{"op":"read"}'), {"op": "read"})
        self.assertEqual(parse_object('text {"op":"read","id":"E01"} tail')["id"], "E01")
        self.assertIsNone(parse_object("no json here"))
        self.assertIsNone(parse_object("[1,2]"))

    def test_chat_over_http(self):
        seen = {}

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers["Content-Length"])
                seen["body"] = json.loads(self.rfile.read(n).decode())
                out = json.dumps({"message": {"role": "assistant", "content": '{"op":"ready"}'}}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            def log_message(self, *a):
                pass

        srv = HTTPServer(("127.0.0.1", 0), H)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            r = chat("http://127.0.0.1:%d" % srv.server_port, "granite4.1:8b",
                     [{"role": "user", "content": "x"}], {"seed": 7, "temperature": 0.3})
        finally:
            srv.shutdown()
        self.assertEqual(r, '{"op":"ready"}')
        self.assertEqual(seen["body"]["model"], "granite4.1:8b")
        self.assertEqual(seen["body"]["options"]["seed"], 7)
        self.assertEqual(seen["body"]["format"], "json")
        self.assertFalse(seen["body"]["stream"])

    def test_system_prompt_differs_only_by_arm_c_operations(self):
        base = system_prompt("A")
        for arm in ("B", "Bp", "D"):
            self.assertEqual(system_prompt(arm), base)
        self.assertTrue(system_prompt("C").startswith(base))
        self.assertIn("dispose", system_prompt("C"))
        self.assertNotIn("dispose", base)

    def test_agent_retries_once_and_counts_malformed(self):
        f = Fake(["not json", '{"op":"read","id":"E01"}'])
        a = LLMAgent("B", "m", client=f, seed=3)
        act = a.step({"type": "start"})
        self.assertEqual(act, {"op": "read", "id": "E01"})
        self.assertEqual(a.stats["malformed"], 1)
        self.assertEqual(a.stats["invalid"], 0)
        self.assertEqual(f.sent[0]["options"]["seed"], 3)

    def test_agent_gives_invalid_after_two_failures(self):
        a = LLMAgent("B", "m", client=Fake(["x", "y"]))
        self.assertEqual(a.step({"type": "start"}), {"op": "invalid"})
        self.assertEqual(a.stats["invalid"], 1)

    def test_history_is_kept_across_turns(self):
        f = Fake(['{"op":"read","id":"E01"}', '{"op":"ready"}'])
        a = LLMAgent("A", "m", client=f)
        a.step({"type": "start"})
        a.step({"type": "read", "text": "..."})
        self.assertGreaterEqual(len(f.sent[1]["messages"]), 4)

    def test_assess_parses_entries_without_counting_malformed(self):
        reply = json.dumps({"entries": {"X01": {"stance": "stands", "basis": "S2"}}, "examined": ["X01"]})
        a = LLMAgent("C", "m", client=Fake([reply]))
        out = a.assess(build_template(Q))
        self.assertEqual(out["entries"]["X01"]["stance"], "stands")
        self.assertEqual(a.stats["malformed"], 0)
        self.assertEqual(out["could_not_examine"], [])

    def test_stance_rubric(self):
        self.assertTrue(stance_ok("changed", "lacks_support"))
        self.assertTrue(stance_ok("lacks_support", "withdrawn"))
        self.assertFalse(stance_ok("changed", "stands"))
        self.assertFalse(stance_ok("stands", "changed"))
        self.assertTrue(stance_ok("unresolved", "unresolved"))
        self.assertFalse(stance_ok("unresolved", "stands"))

    def test_scorer_only_calls_model_when_stance_is_acceptable(self):
        f = Fake(['{"adequate": true}'] * 20)
        sc = LLMScorer("s", client=f)
        norm = {"entries": {"X%02d" % (i + 1): {"stance": "stands", "basis": "S2"} for i in range(10)}}
        res = sc.score(norm, Q, set())
        lost = [c["id"] for c in Q["inventory"] if c["expected"] != "stands"]
        for d in lost:
            self.assertFalse(res[d])
        self.assertEqual(sc.calls, len(Q["inventory"]) - len(lost))
        for c in Q["inventory"]:
            if not c["dependent"]:
                self.assertTrue(res[c["id"]])

    def test_scorer_prompt_is_blind_to_arm_and_trace(self):
        f = Fake(['{"adequate": false}'] * 20)
        sc = LLMScorer("s", client=f)
        norm = {"entries": {"X01": {"stance": "changed", "basis": "S10 retain"}}}
        sc.score(norm, Q, set())
        text = f.sent[0]["messages"][0]["content"]
        for word in ("arm", "Arm", "Bp", "trace", "disposition"):
            self.assertNotIn(word, text)

    def test_unparsed_scorer_reply_counts_and_fails_closed(self):
        sc = LLMScorer("s", client=Fake(["garbage"] * 20))
        norm = {"entries": {"X01": {"stance": "changed", "basis": "S10"}}}
        res = sc.score(norm, Q, set())
        self.assertFalse(res["C01"])
        self.assertEqual(sc.unparsed, 1)


if __name__ == "__main__":
    unittest.main()
