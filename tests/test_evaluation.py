"""Synthetic cohort evaluation tests — stdlib unittest only, no network.

Run:  python3 -m unittest tests.test_evaluation -v
"""
import copy
import json
import unittest

from attackertrail.context_store import LocalContextStore
from attackertrail.engine import Engine
from eval.cohort_eval import (build_trial_descriptors, canonical_check,
                              run_evaluation)


class CanonicalScoresGateTests(unittest.TestCase):
    """Canonical demo scores must stay exact across the run_scenario
    refactor and any evaluation work."""

    def test_canonical_scores_exact(self):
        engine = Engine(store=LocalContextStore())
        case_a = engine.run("case-a")
        self.assertEqual((case_a["risk_score"], case_a["recommendation"]),
                         (80.3, "block"))
        case_b = engine.run("case-b")
        self.assertEqual((case_b["risk_score"], case_b["recommendation"],
                          case_b["fingerprint"]["matched_fields"]),
                         (81.4, "block", 6))
        baseline = engine.run("case-b", mode="baseline")
        self.assertEqual((baseline["risk_score"],
                          baseline["recommendation"]),
                         (45.1, "escalate"))
        case_c = engine.run("case-c")
        self.assertEqual((case_c["risk_score"], case_c["recommendation"]),
                         (13.8, "allow"))
        case_d = engine.run("case-d")
        self.assertEqual((case_d["risk_score"], case_d["recommendation"],
                          case_d["fingerprint"]["matched_fields"]),
                         (50.9, "escalate", 3))

    def test_canonical_check_helper_matches(self):
        check = canonical_check()
        self.assertEqual(check["case_a"]["score"], 80.3)
        self.assertEqual(check["case_b"]["score"], 81.4)
        self.assertEqual(check["case_b"]["matched_fields"], 6)
        self.assertEqual(check["case_b_baseline"]["score"], 45.1)
        self.assertEqual(check["case_c"]["score"], 13.8)
        self.assertEqual(check["case_d"]["score"], 50.9)
        self.assertEqual(check["case_d"]["matched_fields"], 3)


class GeneratedScenarioTests(unittest.TestCase):
    def test_run_scenario_and_verdict_use_stored_fingerprint(self):
        # A generated scenario id is not in SCENARIOS; the human-verdict
        # trail update must use the fingerprint stored on the case.
        descriptor = build_trial_descriptors(seed=7, scale="smoke")[0]
        engine = Engine(store=LocalContextStore())
        seed_case = engine.run_scenario(
            copy.deepcopy(descriptor["seed_scenario"]))
        self.assertEqual(seed_case["_fingerprint"],
                         descriptor["seed_scenario"]["fingerprint"])
        self.assertIsNotNone(seed_case["fingerprint_trail"])
        verdict = engine.verdict(seed_case["case_id"], "block")
        transition = verdict["human_verdict"]["trail_transition"]
        self.assertEqual((transition["from"], transition["to"]),
                         ("suspected", "confirmed"))
        # The returning case then recognises the confirmed trail.
        return_case = engine.run_scenario(
            copy.deepcopy(descriptor["case_scenario"]))
        self.assertEqual(return_case["fingerprint"]["matched_fields"], 6)
        self.assertEqual(return_case["fingerprint"]["status"], "confirmed")


class GeneratorDeterminismTests(unittest.TestCase):
    def test_same_seed_same_cases(self):
        first = build_trial_descriptors(seed=20261221, scale="smoke")
        second = build_trial_descriptors(seed=20261221, scale="smoke")
        self.assertEqual(json.dumps(first, sort_keys=True),
                         json.dumps(second, sort_keys=True))

    def test_different_seed_different_cases(self):
        first = build_trial_descriptors(seed=20261221, scale="smoke")
        other = build_trial_descriptors(seed=20261222, scale="smoke")
        self.assertNotEqual(json.dumps(first, sort_keys=True),
                            json.dumps(other, sort_keys=True))

    def test_generated_scenario_ids_unique(self):
        descriptors = build_trial_descriptors(seed=99, scale="smoke")
        ids = [d["case_scenario"]["id"] for d in descriptors]
        ids += [d["seed_scenario"]["id"] for d in descriptors
                if d["seed_scenario"] is not None]
        self.assertEqual(len(ids), len(set(ids)))


class SmokeRunTests(unittest.TestCase):
    def test_smoke_run_completes_with_metrics_shape(self):
        results = run_evaluation(seed=20261221, scale="smoke")
        self.assertEqual(results["seed"], 20261221)
        self.assertEqual(results["scale"], "smoke")
        self.assertGreaterEqual(results["runtime_seconds"], 0)
        for cohort in ("returning_attacker", "returning_attacker_baseline",
                       "genuine_normal", "genuine_lookalike",
                       "genuine_hard_negative", "novel_attacker",
                       "poisoning"):
            summary = results["cohorts"][cohort]
            self.assertGreater(summary["n"], 0, cohort)
            self.assertEqual(sum(summary["counts"].values()), summary["n"],
                             cohort)
            self.assertEqual(set(summary["rates"]),
                             {"block", "escalate", "allow"}, cohort)
        paired = results["paired_returning_attacker"]
        self.assertEqual(paired["n_pairs"],
                         results["cohorts"]["returning_attacker"]["n"])
        self.assertEqual(len(paired["delta_bootstrap95_ci"]), 2)
        self.assertLessEqual(paired["delta_bootstrap95_ci"][0],
                             paired["delta_bootstrap95_ci"][1])
        self.assertEqual(len(results["drift_curve"]), 7)
        self.assertEqual([row["k_changed_fields"]
                          for row in results["drift_curve"]],
                         list(range(7)))
        self.assertEqual(len(results["evasion"]), 6)
        self.assertEqual([row["distractors"]
                          for row in results["retrieval_isolation"]],
                         [0, 10, 50, 200])
        self.assertEqual([row["prevalence"]
                          for row in results["ppv_illustrative"]],
                         [0.001, 0.01, 0.05])
        self.assertIsInstance(results["failure_examples"], list)
        self.assertEqual(results["canonical_check"]["case_b"]["score"], 81.4)


if __name__ == "__main__":
    unittest.main()
