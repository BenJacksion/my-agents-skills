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
        self.assertEqual(validate_state(self.state), [])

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
