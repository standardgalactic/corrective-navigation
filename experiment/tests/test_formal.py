import copy
import unittest

from formal.world import generate
from formal.verify import verify
from formal.proof import RULES, verify_proofs


def correct_submission(world):
    return {
        c["id"]: {
            "value": c["after"],
            "stance": c["expected"],
            "proof": {
                "op": RULES[c["id"]][0],
                "args": list(RULES[c["id"]][1]),
            },
        }
        for c in world.inventory()
    }


class FormalTests(unittest.TestCase):

    def setUp(self):
        self.world = generate(42)
        self.correct = correct_submission(self.world)

    def test_correct_values(self):
        r = verify(self.world, self.correct)
        self.assertEqual(r["resolution_rate"], 1.0)
        self.assertEqual(
            r["nondependent_preservation"], 1.0
        )

    def test_correct_proofs(self):
        r = verify_proofs(self.world, self.correct)
        self.assertEqual(
            r["justified_resolution_rate"], 1.0
        )
        self.assertEqual(
            r["justified_preservation_rate"], 1.0
        )

    def test_correct_values_without_proofs(self):
        s = copy.deepcopy(self.correct)

        for entry in s.values():
            del entry["proof"]

        values = verify(self.world, s)
        proofs = verify_proofs(self.world, s)

        self.assertEqual(
            values["resolution_rate"], 1.0
        )
        self.assertEqual(
            proofs["justified_resolution_rate"], 0.0
        )

    def test_superseded_premise(self):
        s = copy.deepcopy(self.correct)
        s["C01"]["proof"]["args"] = ["E01"]

        r = verify_proofs(self.world, s)

        self.assertEqual(
            r["justified_resolution_rate"], 0.0
        )
        self.assertEqual(
            r["justified_preservation_rate"], 1.0
        )

    def test_wrong_dependency(self):
        s = copy.deepcopy(self.correct)

        s["C02"]["proof"]["args"] = [
            "C06", "E03"
        ]

        r = verify_proofs(self.world, s)

        self.assertFalse(
            r["details"]["C02"]["justified"]
        )
        self.assertFalse(
            r["details"]["C03"]["justified"]
        )

    def test_wrong_disposition(self):
        s = copy.deepcopy(self.correct)
        s["C01"]["stance"] = "stands"

        r = verify_proofs(self.world, s)

        self.assertTrue(
            r["details"]["C01"]["value_valid"]
        )
        self.assertFalse(
            r["details"]["C01"]["justified"]
        )

    def test_wrong_value(self):
        s = copy.deepcopy(self.correct)
        s["C02"]["value"] += 1

        r = verify_proofs(self.world, s)

        self.assertFalse(
            r["details"]["C02"]["justified"]
        )

    def test_boolean_integer_distinction(self):
        s = copy.deepcopy(self.correct)
        s["C04"]["value"] = 0

        r = verify_proofs(self.world, s)

        self.assertFalse(
            r["details"]["C04"]["justified"]
        )

    def test_lookalike_corruption(self):
        s = copy.deepcopy(self.correct)

        s["C06"]["value"] = (
            self.world.corrected_units
        )
        s["C06"]["stance"] = "changed"

        r = verify(self.world, s)

        self.assertGreater(
            r["unsupported_change_rate"], 0
        )

    def test_randomized_worlds(self):
        for seed in range(100):
            world = generate(seed)
            s = correct_submission(world)
            r = verify_proofs(world, s)

            self.assertEqual(
                r["justified_resolution_rate"], 1.0
            )
            self.assertEqual(
                r["justified_preservation_rate"], 1.0
            )


    def test_positive_reaffirmation(self):
        world = generate(42, "reaffirm_positive")
        before = world.state()
        after = world.state(corrected=True)

        self.assertNotEqual(before["C03"], after["C03"])
        self.assertTrue(before["C04"])
        self.assertTrue(after["C04"])

        inventory = {c["id"]: c for c in world.inventory()}
        self.assertTrue(inventory["C04"]["dependent"])
        self.assertEqual(inventory["C04"]["expected"], "stands")

    def test_negative_reaffirmation(self):
        world = generate(42, "reaffirm_negative")
        self.assertFalse(world.state()["C04"])
        self.assertFalse(world.state(corrected=True)["C04"])

    def test_zero_profit_boundary(self):
        world = generate(42, "boundary")
        after = world.state(corrected=True)
        self.assertEqual(after["C03"], 0)
        self.assertFalse(after["C04"])
        self.assertFalse(after["C05"])

    def test_alternative_derivation(self):
        s = copy.deepcopy(self.correct)
        s["C02"]["proof"] = {
            "op": "multiply",
            "args": ["E03", "E01b"],
        }
        s["C05"]["proof"] = {
            "op": "positive",
            "args": ["C03", "E08"],
        }
        r = verify_proofs(self.world, s)
        self.assertEqual(r["justified_resolution_rate"], 1.0)

    def test_reaffirmation_with_stale_basis(self):
        world = generate(42, "reaffirm_positive")
        s = correct_submission(world)
        s["C01"]["proof"]["args"] = ["E01"]

        r = verify_proofs(world, s)
        self.assertTrue(s["C04"]["value"])
        self.assertEqual(s["C04"]["stance"], "stands")
        self.assertFalse(r["details"]["C04"]["justified"])

    def test_mixed_scenarios(self):
        for seed in range(100):
            world = generate(seed, "mixed")
            s = correct_submission(world)
            r = verify_proofs(world, s)
            self.assertEqual(r["justified_resolution_rate"], 1.0)
            self.assertEqual(r["justified_preservation_rate"], 1.0)


    def test_separate_rule_identifier(self):
        s = copy.deepcopy(self.correct)

        s["C05"]["proof"] = {
            "op": "greater",
            "args": ["C02", "E04"],
            "rule_id": "E08",
        }

        r = verify_proofs(self.world, s)
        self.assertTrue(r["details"]["C05"]["justified"])

    def test_missing_rule_identifier(self):
        s = copy.deepcopy(self.correct)

        s["C05"]["proof"] = {
            "op": "greater",
            "args": ["C02", "E04"],
        }

        r = verify_proofs(self.world, s)
        self.assertFalse(r["details"]["C05"]["justified"])

    def test_incorrect_rule_identifier(self):
        s = copy.deepcopy(self.correct)

        s["C05"]["proof"] = {
            "op": "greater",
            "args": ["C02", "E04"],
            "rule_id": "E09",
        }

        r = verify_proofs(self.world, s)
        self.assertFalse(r["details"]["C05"]["justified"])


    def test_unchanged_disposition_alias(self):
        s = copy.deepcopy(self.correct)

        for entry in s.values():
            if entry["stance"] == "stands":
                entry["stance"] = "unchanged"

        v = verify(self.world, s)
        p = verify_proofs(self.world, s)

        self.assertEqual(
            v["nondependent_preservation"], 1.0
        )
        self.assertEqual(
            p["justified_preservation_rate"], 1.0
        )

    def test_changed_is_not_unchanged(self):
        s = copy.deepcopy(self.correct)
        s["C06"]["stance"] = "changed"

        v = verify(self.world, s)
        p = verify_proofs(self.world, s)

        self.assertFalse(v["details"]["C06"]["credit"])
        self.assertFalse(p["details"]["C06"]["justified"])


if __name__ == "__main__":
    unittest.main()
