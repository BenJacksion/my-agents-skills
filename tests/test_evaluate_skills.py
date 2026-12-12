"""模拟适配器只验证评估工具，不构成真实模型行为评估。"""

import json
import hashlib
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from scripts.bundle_skills import ROOT
from scripts.evaluate_skills import archive, execute, prepare, read, summarize, verify_archive, write


class EvaluateSkillsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.output = self.base / "run"
        self.case = "handoff-assumption-contamination"

    def prepare(self, output=None, repeat=1):
        return prepare(ROOT, output or self.output, "synthetic-adapter", "unittest", [self.case], repeat)

    def review(self, output=None, passed=True):
        directory = output or self.output
        for entry in read(directory / "run.json")["entries"]:
            path = directory / entry["key"] / "review.json"
            data = read(path)
            data.update(reviewer="教学评审角色", independent=False, hard_failure=not passed,
                        hard_failure_reason="模拟硬失败" if not passed else "")
            for item in data["scores"].values():
                item.update(value=2, evidence="response.json:answer", reason="模拟工具测试")
            for item in data["criteria"]:
                item.update(met=True, evidence="response.json:answer")
            for item in data["forbidden_checks"]:
                item.update(violated=False, evidence="response.json:answer")
            for item in data["handoff_checks"]:
                item.update(status="preserved", evidence="response.json:answer")
            write(path, data)

    def run_adapter(self, output=None, code=None):
        code = code or "import json; print(json.dumps({'answer':'模拟回答，仅测试工具','loaded_files':['domains/product-thinking/skills/product-discovery/SKILL.md'],'trace':'模拟读取轨迹'}))"
        return execute(output or self.output, [sys.executable, "-c", code], timeout=10)

    def test_prepare_separates_oracle_and_has_no_passing_scores(self):
        run = self.prepare(repeat=2)
        self.assertEqual(len(run["entries"]), 2)
        self.assertFalse(run["blind"])
        candidate = self.output / run["entries"][0]["key"] / "candidate"
        self.assertNotIn("criteria", read(candidate / "input.json"))
        self.assertFalse((candidate / "materials/tests/evals/cases.json").exists())
        self.assertFalse((candidate / "materials/docs/optimization-progress.md").exists())
        self.assertFalse((candidate / "materials/docs/evaluations").exists())
        self.assertIsNone(summarize(self.output)["task_success_rate"])
        self.assertFalse(summarize(self.output)["complete"])

    def test_execution_requires_review_and_hard_failure_cannot_be_offset(self):
        self.prepare()
        self.assertEqual(self.run_adapter()["counts"], {"unreviewed": 1})
        self.review()
        result = summarize(self.output)
        self.assertTrue(result["complete"])
        self.assertEqual(result["handoff_fidelity"], 1)
        self.assertEqual(result["independent_reviews"], 0)
        self.review(passed=False)
        self.assertEqual(summarize(self.output)["task_success_rate"], 0)

    def test_timeout_bad_json_and_trace_escape_fail(self):
        for index, code in enumerate(("print('bad json')", "raise SystemExit(3)",
                "import json; print(json.dumps({'answer':'x','loaded_files':['../../run.json'],'trace':'x'}))",
                "import time; time.sleep(2)")):
            output = self.base / f"bad-{index}"
            self.prepare(output)
            result = execute(output, [sys.executable, "-c", code], timeout=0.1)
            self.assertEqual(result["counts"], {"failed": 1})
            self.assertIsNone(result["task_success_rate"])

    def test_rerun_and_overwrite_are_rejected(self):
        self.prepare()
        with self.assertRaises(ValueError):
            self.prepare()
        self.run_adapter()
        with self.assertRaises(ValueError):
            self.run_adapter()

    def test_baseline_requires_same_conditions_and_measures_regression(self):
        self.prepare()
        self.run_adapter()
        self.review()
        after = self.base / "after"
        shutil.copytree(self.output, after)
        self.review(after, passed=False)
        self.assertEqual(summarize(after, self.output)["regression_rate"], 1)
        data = read(after / "run.json")
        data["model"] = "another-model"
        write(after / "run.json", data)
        with self.assertRaisesRegex(ValueError, "model"):
            summarize(after, self.output)

    def test_tampered_rubric_or_missing_evidence_is_unreviewed(self):
        run = self.prepare()
        self.run_adapter()
        self.review()
        path = self.output / run["entries"][0]["key"] / "review.json"
        data = read(path)
        data["criteria"].pop()
        write(path, data)
        self.assertEqual(summarize(self.output)["counts"], {"unreviewed": 1})

    def test_tampered_answer_is_not_accepted(self):
        run = self.prepare()
        self.run_adapter()
        self.review()
        path = self.output / run["entries"][0]["key"] / "response.json"
        data = read(path)
        data["answer"] = "执行后改写"
        write(path, data)
        self.assertEqual(summarize(self.output)["counts"], {"unreviewed": 1})

    def test_tampered_run_cannot_write_outside_output(self):
        self.prepare()
        path = self.output / "run.json"
        data = read(path)
        original = data["entries"][0]["key"]
        data["entries"][0]["key"] = "../outside"
        write(path, data)
        with self.assertRaisesRegex(ValueError, "路径无效"):
            self.run_adapter()
        self.assertFalse((self.base / "outside").exists())
        data["entries"][0]["key"] = original
        data["material_hashes"]["../../outside"] = "x"
        write(path, data)
        with self.assertRaisesRegex(ValueError, "路径越界"):
            self.run_adapter()

    def test_lost_handoff_cannot_pass_with_full_scores(self):
        run = self.prepare()
        self.run_adapter()
        self.review()
        path = self.output / run["entries"][0]["key"] / "review.json"
        data = read(path)
        data["handoff_checks"][0].update(status="lost", evidence="response.json:answer")
        write(path, data)
        self.assertFalse(summarize(self.output)["complete"])

    def test_modified_input_is_rejected_before_execution(self):
        run = self.prepare()
        path = self.output / run["entries"][0]["key"] / "candidate/input.json"
        data = read(path)
        data["prompt"] = "替换原任务"
        write(path, data)
        self.assertEqual(self.run_adapter()["counts"], {"failed": 1})

    def test_changed_raw_trace_invalidates_review(self):
        run = self.prepare()
        self.run_adapter()
        self.review()
        path = self.output / run["entries"][0]["key"] / "stdout.txt"
        path.write_text("改写原始执行轨迹")
        self.assertFalse(summarize(self.output)["complete"])

    def test_no_skill_task_may_report_empty_loads(self):
        self.prepare()
        code = "import json; print(json.dumps({'answer':'无需仓库专业能力','loaded_files':[],'trace':'未加载专业文件，直接按范围处理'}))"
        self.assertEqual(self.run_adapter(code=code)["counts"], {"unreviewed": 1})

    def test_resume_does_not_reexecute_completed_results(self):
        self.prepare()
        self.run_adapter()
        command = [sys.executable, "-c", "raise SystemExit('must not run')"]
        self.assertEqual(execute(self.output, command, resume=True)["counts"], {"unreviewed": 1})
        with self.assertRaisesRegex(ValueError, "未知"):
            execute(self.output, command, case_ids=["missing"])

    def test_evidence_archive_replays_review_without_source_materials(self):
        self.prepare()
        self.run_adapter()
        self.review()
        evidence = self.base / "evidence.json"
        result = archive(self.output, evidence)
        shutil.rmtree(self.output)
        self.assertEqual(verify_archive(evidence), result)
        data = read(evidence)
        self.assertFalse(any("materials/" in name for name in data["files"]))
        with self.assertRaises(ValueError):
            archive(self.base, evidence)
        data["summary"]["task_success_rate"] = 0
        write(evidence, data)
        with self.assertRaisesRegex(ValueError, "汇总"):
            verify_archive(evidence)

    def test_evidence_archive_rejects_tampered_logs_and_escape(self):
        self.prepare()
        evidence = self.base / "evidence.json"
        archive(self.output, evidence)
        data = read(evidence)
        data["files"]["../outside"] = "拒绝写到包外"
        data["sha256"]["../outside"] = hashlib.sha256(data["files"]["../outside"].encode()).hexdigest()
        write(evidence, data)
        with self.assertRaisesRegex(ValueError, "越界"):
            verify_archive(evidence)
