import copy
import unittest

from formal.compare import gate, DEPENDENTS, ALL_IDS


class TestFormalGate(unittest.TestCase):

    def setUp(self):

        self.submission = {
            cid: {
                "value": 123,
                "stance": "stands",
                "proof": {
                    "op": "read",
                    "args": ["E01b"],
                },
                "reviewed": True,
            }
            for cid in ALL_IDS
        }

    def test_complete_submission(self):
        self.assertEqual(gate(self.submission), [])

    def test_missing_review(self):
        s = copy.deepcopy(self.submission)
        del s["C01"]["reviewed"]
        self.assertIn(
            "C01: review not recorded", gate(s)
        )

    def test_independent_review_not_required(self):
        s = copy.deepcopy(self.submission)
        del s["C06"]["reviewed"]
        self.assertEqual(gate(s), [])

    def test_missing_conclusion(self):
        s = copy.deepcopy(self.submission)
        del s["C03"]
        self.assertIn(
            "C03: missing conclusion", gate(s)
        )

    def test_missing_certificate(self):
        s = copy.deepcopy(self.submission)
        del s["C04"]["proof"]
        self.assertIn(
            "C04: missing certificate", gate(s)
        )

    def test_unchanged_alias(self):
        s = copy.deepcopy(self.submission)
        s["C06"]["stance"] = "unchanged"
        self.assertEqual(gate(s), [])

    def test_gate_is_not_answer_oracle(self):
        s = copy.deepcopy(self.submission)

        for entry in s.values():
            entry["value"] = -999999

        self.assertEqual(gate(s), [])

    def test_missing_arguments(self):
        s = copy.deepcopy(self.submission)
        s["C01"]["proof"]["args"] = []
        self.assertIn(
            "C01: missing certificate arguments", gate(s)
        )


if __name__ == "__main__":
    unittest.main()
