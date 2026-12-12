"""模拟 CLI 事件与输出，测试不会调用真实模型或个人账号。"""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts.codex_eval_adapter import connection_overrides, evaluate


class CodexAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "materials").mkdir()
        (self.root / "materials/SKILL.md").write_text("# 方法\n")
        (self.root / "review.json").write_text("评分 oracle 不应复制")
        self.payload = {"model": "test-model", "materials": "materials", "prompt": "测试"}

    def cli(self, command, **kwargs):
        if "--version" in command:
            return subprocess.CompletedProcess(command, 0, "codex-cli test\n", "")
        self.assertIn("--ephemeral", command)
        self.assertIn("--ignore-rules", command)
        self.assertEqual(command[command.index("--sandbox") + 1], "read-only")
        self.assertEqual(command[command.index("--model") + 1], "test-model")
        cwd = Path(kwargs["cwd"])
        self.assertFalse((cwd / "review.json").exists())
        self.assertTrue((cwd / "materials/SKILL.md").exists())
        response = {"answer": "模型回答", "loaded_files": ["SKILL.md"], "trace": "读取方法"}
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(response))
        events = [{"type": "item.completed", "item": {"type": "command_execution", "command": "cat materials/SKILL.md", "exit_code": 0}},
                  {"type": "turn.completed", "usage": {"input_tokens": 8, "output_tokens": 4}}]
        return subprocess.CompletedProcess(command, 0, "\n".join(json.dumps(event) for event in events), "")

    def test_fresh_cli_snapshot_preserves_trace_and_actual_usage(self):
        with patch("scripts.codex_eval_adapter.subprocess.run", side_effect=self.cli):
            response = evaluate(self.payload, self.root)
        self.assertEqual(response["answer"], "模型回答")
        self.assertIn("cat materials/SKILL.md", response["trace"])
        self.assertEqual(response["usage"]["input_tokens"], 8)
        self.assertFalse(response["adapter"]["blind"])

    def test_cli_failure_and_missing_answer_are_not_success(self):
        def fail(command, **kwargs):
            if "--version" in command:
                return subprocess.CompletedProcess(command, 0, "codex-cli test", "")
            return subprocess.CompletedProcess(command, 1, "", "test failure")

        with patch("scripts.codex_eval_adapter.subprocess.run", side_effect=fail), patch("sys.stderr"):
            with self.assertRaisesRegex(ValueError, "退出码"):
                evaluate(self.payload, self.root)

    def test_material_symlink_and_missing_model_are_rejected(self):
        self.payload["model"] = ""
        with self.assertRaises(ValueError):
            evaluate(self.payload, self.root)
        self.payload["model"] = "test-model"
        (self.root / "materials/link").symlink_to(self.root / "review.json")
        with self.assertRaisesRegex(ValueError, "符号链接"):
            evaluate(self.payload, self.root)

    def test_connection_token_never_appears_in_command_arguments(self):
        environment = {}
        settings = {"model_provider": "local-test", "model_providers": {"local-test": {
            "name": "test", "base_url": "http://localhost:1234/v1", "wire_api": "responses",
            "experimental_bearer_token": "synthetic-secret", "requires_openai_auth": False}}}
        command = connection_overrides(settings, environment)
        self.assertNotIn("synthetic-secret", " ".join(command))
        self.assertEqual(environment["SKILL_EVAL_PROVIDER_TOKEN"], "synthetic-secret")
        settings["model_providers"]["local-test"]["base_url"] += "?key=synthetic-secret"
        with self.assertRaises(ValueError):
            connection_overrides(settings, {})
