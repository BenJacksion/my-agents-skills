"""仅校验评估材料的完整性；不把数据集检查当作模型行为评估。"""

import json
import unittest
from pathlib import Path

from scripts.bundle_skills import inventory
from scripts.evaluate_skills import verify_archive


ROOT = Path(__file__).resolve().parents[1]


class EvaluationDatasetTests(unittest.TestCase):
    def test_cases_reference_existing_capabilities_and_context(self):
        cases = json.loads((ROOT / "tests/evals/cases.json").read_text(encoding="utf-8"))
        known = {item["name"] for item in inventory(ROOT)}
        self.assertEqual(len(cases), len({case["id"] for case in cases}))
        self.assertEqual({case["category"] for case in cases}, {"专项", "边界", "交接", "缺失与冲突"})
        for case in cases:
            with self.subTest(case=case["id"]):
                self.assertTrue(case["prompt"].strip())
                self.assertTrue(case["criteria"] and case["forbidden_claims"])
                self.assertTrue(set(case["acceptable_primary"]) <= known)
                self.assertTrue(set(case["required_skills"]) <= known)
                for relative in case["context"]:
                    path = (ROOT / relative).resolve()
                    self.assertTrue(path.is_relative_to(ROOT) and path.is_file())

    def test_failure_examples_are_explicitly_synthetic_or_have_observed_output(self):
        failures = json.loads((ROOT / "tests/evals/failures.json").read_text(encoding="utf-8"))
        cases = json.loads((ROOT / "tests/evals/cases.json").read_text(encoding="utf-8"))
        ids = {case["id"] for case in cases}
        self.assertEqual(len(failures), len({item["id"] for item in failures}))
        for item in failures:
            self.assertIn(item["origin"], {"synthetic", "observed"})
            self.assertIn(item["case_id"], ids)
            self.assertIn(item["regression"], ids)
            self.assertTrue(all(item[field] for field in ("input", "bad_output", "cause", "expected", "fix")))
            if item["origin"] == "observed":
                self.assertTrue(item["observed_output"])
                for field in ("observed_output", "regression_evidence"):
                    if field not in item:
                        continue
                    relative, pointer = item[field].split("#", 1)
                    path = (ROOT / relative).resolve()
                    self.assertTrue(path.is_relative_to(ROOT) and path.is_file())
                    self.assertTrue(pointer.startswith("/files/"))
                    key = pointer.removeprefix("/files/").replace("~1", "/").replace("~0", "~")
                    evidence = json.loads(path.read_text(encoding="utf-8"))
                    answer = json.loads(evidence["files"][key])["answer"]
                    self.assertTrue(answer.strip())
                    if field == "observed_output":
                        self.assertEqual(answer, item["bad_output"])
                    elif item["status"] == "regression_passed_non_independent":
                        self.assertEqual(evidence["summary"]["results"][key.split("/")[0]]["status"], "passed")
            else:
                self.assertIsNone(item["observed_output"])

    def test_recorded_evaluations_preserve_raw_artifacts_and_review_results(self):
        for path in sorted((ROOT / "tests/evals/runs").glob("*.json")):
            with self.subTest(archive=path.name):
                summary = verify_archive(path)
                self.assertFalse(summary["blind"])
                self.assertEqual(sum(summary["counts"].values()), summary["scheduled"])
