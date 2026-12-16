"""状态反例验证不代表模型实际遵循协议。"""

import copy
import unittest

from scripts.task_state import ROOT, load, validate_state


class TaskStateTests(unittest.TestCase):
    def setUp(self):
        self.state = load(ROOT / "docs/cases/workflow/task.yaml")

    def test_teaching_snapshot(self):
        self.assertEqual(validate_state(self.state), [])

    def test_false_completion_and_missing_evidence(self):
        self.state["task"]["status"] = "completed"
        self.assertTrue(validate_state(self.state))
        self.state["verification"][0]["status"] = "passed"
        self.assertTrue(validate_state(self.state))
        self.state["verification"][0]["evidence_ids"] = ["E-001"]
        self.assertTrue(validate_state(self.state))
        self.state["handoff"].update(status="accepted", accepted_by="应用设计负责人")
        self.state["evidence"][0].update(scope="教学交接", result="模拟接收方确认输入足够")
        self.state["verification"][0].pop("reason")
        self.assertEqual(validate_state(self.state), [])

    def test_required_handoff_rejects_premature_completion(self):
        for status in ("proposed", "rejected", None):
            with self.subTest(status=status):
                state = copy.deepcopy(self.state)
                state["task"]["status"] = "completed"
                state["verification"][0].update(status="passed", evidence_ids=["E-001"])
                if status:
                    state["handoff"]["status"] = status
                else:
                    del state["handoff"]
                self.assertTrue(validate_state(state, self.state))

    def test_completion_without_required_handoff(self):
        task = self.state["task"]
        task.update(status="completed", success_criteria=["核对教学目标"])
        self.state["verification"][0].update(criterion="核对教学目标", status="passed", evidence_ids=["E-001"])
        self.state["verification"][0].pop("reason")
        task["requires_handoff"] = False
        self.assertEqual(validate_state(self.state), [])
        del task["requires_handoff"], self.state["handoff"]
        self.assertEqual(validate_state(self.state), [])

    def test_legacy_handoff_and_rejected_rework(self):
        del self.state["task"]["requires_handoff"]
        self.state["handoff"].update(status="rejected", reason="缺少接口责任人")
        before = copy.deepcopy(self.state)
        self.state["handoff"].update(status="proposed", reason="已补责任人，等待确认")
        self.assertEqual(validate_state(self.state, before), [])
        self.state["task"]["status"] = "completed"
        self.state["verification"][0].update(status="passed", evidence_ids=["E-001"])
        self.assertIn("任务完成需要接收方确认交接", validate_state(self.state))

    def test_required_handoff_cannot_be_dropped_without_revision(self):
        state = copy.deepcopy(self.state)
        state["task"]["requires_handoff"] = False
        self.assertTrue(validate_state(state, self.state))

    def test_retry_budget_cannot_be_reset_by_editing_counters(self):
        before = copy.deepcopy(self.state)
        before["task"]["status"] = "waiting"
        before["workflow"]["attempt"] = 3
        for change in ({"attempt": 1}, {"attempt": 3, "max_attempts": 4}, None):
            with self.subTest(change=change):
                state = copy.deepcopy(self.state)
                if change:
                    state["workflow"].update(change, return_reason="再试一次")
                else:
                    del state["workflow"]
                self.assertTrue(validate_state(state, before))

    def test_retry_reset_requires_new_evidence_and_reason(self):
        before = copy.deepcopy(self.state)
        before["workflow"]["attempt"] = 2
        entry = dict(self.state["evidence"][0], id="E-002")
        self.state["evidence"].append(entry)
        self.assertTrue(validate_state(self.state, before))
        self.state["workflow"]["return_reason"] = "按新输入复核"
        self.assertTrue(validate_state(self.state, before))
        entry.update(result="新接口响应", status="not_run")
        self.assertTrue(validate_state(self.state, before))
        entry.update(status="failed")
        self.assertEqual(validate_state(self.state, before), [])
        self.state["workflow"]["max_attempts"] = 4
        self.assertTrue(validate_state(self.state, before))
        entry.update(kind="user_input", result="同意改为四次", status="passed")
        self.state["workflow"]["budget_approval_id"] = "E-002"
        self.assertEqual(validate_state(self.state, before), [])

    def test_waiting_resumes_only_with_fresh_budget_approval(self):
        before = copy.deepcopy(self.state)
        before["task"]["status"] = "waiting"
        before["workflow"]["attempt"] = 3
        before["evidence"].append(dict(before["evidence"][0], id="E-002", kind="user_input",
                                       source="用户消息", result="原预算两次"))
        state = copy.deepcopy(before)
        state["task"]["status"] = "in_progress"
        state["workflow"].update(max_attempts=4, return_reason="用户调整预算", budget_approval_id="E-002")
        self.assertTrue(validate_state(state, before))
        state["evidence"][-1]["result"] = "同意改为四次"
        self.assertTrue(validate_state(state, before))
        state["evidence"][-1] = before["evidence"][-1]
        state["workflow"]["budget_approval_id"] = "E-003"
        self.assertTrue(validate_state(state, before))
        entry = dict(state["evidence"][-1], id="E-003", result="同意改为四次")
        state["evidence"].append(entry)
        for change in ({"status": "failed"}, {"kind": "synthetic"}, {"revision": 2}):
            with self.subTest(change=change):
                state["evidence"][-1] = dict(entry, **change)
                self.assertTrue(validate_state(state, before))
        state["evidence"][-1] = entry
        self.assertEqual(validate_state(state, before), [])

    def test_new_node_or_revision_has_its_own_budget(self):
        before = copy.deepcopy(self.state)
        before["workflow"]["attempt"] = 2
        self.state["workflow"]["node"] = "S5"
        self.assertEqual(validate_state(self.state, before), [])
        self.state["workflow"]["node"] = before["workflow"]["node"]
        self.state["task"].update(revision=2, objective="重新核对上线范围")
        self.state["evidence"][0]["revision"] = 2
        self.assertEqual(validate_state(self.state, before), [])

    def test_assumption_is_not_fact(self):
        self.state["facts"][0]["evidence_ids"] = ["A-001"]
        self.assertTrue(validate_state(self.state))

    def test_reject_unknown_duplicate_and_wrong_type(self):
        for mutation in (
            lambda s: s.update(extra=True),
            lambda s: s["task"].update(revision=True),
            lambda s: s["facts"].append(s["facts"][0]),
            lambda s: s["task"].update(objective=" "),
            lambda s: s["evidence"][0].update(status="pending"),
        ):
            state = copy.deepcopy(self.state)
            mutation(state)
            self.assertTrue(validate_state(state))

    def test_reject_stale_and_failed_evidence(self):
        for field, value in (("revision", 2), ("status", "failed")):
            state = copy.deepcopy(self.state)
            state["evidence"][0][field] = value
            self.assertTrue(validate_state(state))

    def test_handoff_preserves_unknowns_and_acceptance(self):
        self.state["handoff"]["status"] = "accepted"
        self.assertTrue(validate_state(self.state))
        self.state["handoff"]["accepted_by"] = "接收方角色（教学）"
        self.assertEqual(validate_state(self.state), [])
        self.state["handoff"]["assumption_ids"] = []
        self.assertTrue(validate_state(self.state))

    def test_revision_invalidates_completion(self):
        before = copy.deepcopy(self.state)
        self.state["task"]["objective"] = "新的目标"
        self.assertTrue(validate_state(self.state, before))
        self.state["task"]["revision"] = 2
        self.assertTrue(validate_state(self.state, before))
        self.state["evidence"][0].update(status="not_run", result="目标变化，重新核验")
        self.state["facts"] = []
        self.assertEqual(validate_state(self.state, before), [])

    def test_terminal_transition_and_loop_budget(self):
        before = copy.deepcopy(self.state)
        before["task"]["status"] = "cancelled"
        self.assertTrue(validate_state(self.state, before))
        self.state["workflow"]["attempt"] = 3
        self.assertTrue(validate_state(self.state))
        self.state["task"]["status"] = "waiting"
        self.assertEqual(validate_state(self.state), [])
