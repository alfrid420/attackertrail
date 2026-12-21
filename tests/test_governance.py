"""Enforced role governance: contributors cannot share, only the
human analyst can verdict/feedback, viewers cannot write."""
import unittest

from attackertrail.context_store import LocalContextStore
from attackertrail.engine import Engine
from attackertrail.governance import GovernanceError, governance_matrix


class GovernanceTests(unittest.TestCase):
    def setUp(self):
        self.store = LocalContextStore()

    def test_contributor_cannot_write_shared_or_promote(self):
        with self.assertRaises(GovernanceError):
            self.store.add_memory("trail", author="signal-scout",
                                  scope="shared")
        mem = self.store.add_memory("finding", author="signal-scout")
        with self.assertRaises(GovernanceError):
            self.store.promote_memory(mem["id"], actor="signal-scout")
        # Arbiter (maintainer) can promote.
        self.assertEqual(
            self.store.promote_memory(mem["id"], actor="risk-arbiter")["scope"],
            "shared")

    def test_viewer_cannot_write(self):
        with self.assertRaises(GovernanceError):
            self.store.add_memory("note", author="auditor")

    def test_only_human_records_feedback(self):
        with self.assertRaises(GovernanceError):
            self.store.record_feedback("r1", "block", ["sim_change"],
                                       actor="risk-arbiter")
        rec = self.store.record_feedback("r1", "block", ["sim_change"])
        self.assertIn("sim_change", rec["weights_changed"])

    def test_only_human_gives_verdict(self):
        engine = Engine()
        case = engine.run("case-a")
        with self.assertRaises(GovernanceError):
            engine.verdict(case["case_id"], "block", actor="risk-arbiter")
        updated = engine.verdict(case["case_id"], "block")
        self.assertEqual(updated["human_verdict"]["decision"], "block")

    def test_matrix_shape(self):
        rows = {r["actor"]: r for r in governance_matrix()}
        self.assertTrue(rows["risk-arbiter"]["can_promote"])
        self.assertFalse(rows["signal-scout"]["can_promote"])
        self.assertTrue(rows["human-analyst"]["can_verdict"])
        self.assertFalse(rows["auditor"]["can_promote"])


if __name__ == "__main__":
    unittest.main()
