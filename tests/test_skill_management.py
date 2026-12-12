"""在临时副本验证依赖、安装失败保护和回滚，不接触个人安装目录。"""

import json
from pathlib import Path
import shutil
import tempfile
import unittest

from scripts.agents_skills import doctor, outdated, read_installation, rollback, switch_installation
from scripts.bundle_skills import ROOT, build_bundle, verify_bundle
from scripts.skill_registry import dependency_files, dependency_order, registry, validate_registry


class SkillManagementTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.source = self.base / "source"
        shutil.copytree(ROOT, self.source, ignore=shutil.ignore_patterns(".git", ".tmp", "__pycache__", ".DS_Store"))
        self.target = self.base / "managed"

    def edit_registry(self, mutation):
        path = self.source / "docs/skill-registry.json"
        data = json.loads(path.read_text())
        mutation(data["skills"])
        path.write_text(json.dumps(data, ensure_ascii=False))

    def test_registry_covers_current_skills(self):
        self.assertEqual(len(registry(self.source)), 28)
        self.assertEqual(validate_registry(self.source), [])

    def test_dependencies_detect_unknown_cycle_and_version(self):
        entries = registry(self.source)
        with self.assertRaisesRegex(ValueError, "未知"):
            dependency_order(entries, ["absent"])
        entries["product-discovery"]["required_skills"] = {"product-thinking": "1.0.0"}
        with self.assertRaisesRegex(ValueError, "循环"):
            dependency_order(entries, ["product-thinking"])
        entries["product-discovery"]["required_skills"] = {"project-design": "9.0.0"}
        with self.assertRaisesRegex(ValueError, "9.0.0"):
            dependency_order(entries, ["product-discovery"])

    def test_minimal_closure_keeps_source_but_not_unrelated_skills(self):
        files, skills = dependency_files(self.source, ["product-discovery"])
        self.assertEqual(skills, ["product-discovery"])
        self.assertIn(Path("domains/product-thinking/research.md"), files)
        self.assertFalse(any("architecture-way" in str(path) for path in files))
        output = self.base / "package"
        manifest = build_bundle(self.source, output, "selection", ["product-discovery"])
        self.assertEqual(verify_bundle(output), manifest)

    def test_invalid_quality_and_reference_are_rejected(self):
        self.edit_registry(lambda data: data["product-discovery"].update(quality="L4"))
        self.assertTrue(validate_registry(self.source))
        self.edit_registry(lambda data: data["product-discovery"].update(quality="unassessed", source="../missing.md"))
        self.assertTrue(validate_registry(self.source))

    def test_resources_cannot_escape_source(self):
        outside = self.base / "outside.md"
        outside.write_text("包外资料不能被读入")
        self.edit_registry(lambda data: data["product-discovery"].update(resources=["../outside.md"]))
        with self.assertRaisesRegex(ValueError, "越界"):
            dependency_files(self.source, ["product-discovery"])

    def test_linked_symlink_and_output_inside_source_are_rejected(self):
        with self.assertRaises(ValueError):
            build_bundle(self.source, self.source / "domains/output", "selection", ["product-discovery"])
        research = self.source / "domains/product-thinking/research.md"
        original = self.source / "domains/product-thinking/original.md"
        research.rename(original)
        research.symlink_to(original)
        with self.assertRaisesRegex(ValueError, "符号链接"):
            dependency_files(self.source, ["product-discovery"])

    def test_install_upgrade_and_rollback(self):
        first = switch_installation(self.source, self.target, ["product-discovery"])
        self.assertFalse(outdated(self.source, self.target)["outdated"])
        research = self.source / "domains/product-thinking/research.md"
        research.write_text(research.read_text() + "\n补充教学来源说明。\n")
        self.assertTrue(outdated(self.source, self.target)["outdated"])
        second = switch_installation(self.source, self.target, upgrade=True)
        self.assertNotEqual(first["current"], second["current"])
        self.assertEqual(doctor(self.source, self.target)["status"], "passed")
        self.assertEqual(rollback(self.target)["current"], first["current"])

    def test_failed_upgrade_preserves_current(self):
        first = switch_installation(self.source, self.target, ["product-discovery"])
        self.edit_registry(lambda data: data["product-discovery"].update(required_skills={"missing": "1.0.0"}))
        with self.assertRaises(ValueError):
            switch_installation(self.source, self.target, upgrade=True)
        self.assertEqual(read_installation(self.target)["current"], first["current"])

    def test_local_edit_is_not_overwritten(self):
        first = switch_installation(self.source, self.target, ["product-discovery"])
        path = Path(first["path"]) / "domains/product-thinking/research.md"
        path.write_text("个人修改")
        with self.assertRaises(ValueError):
            switch_installation(self.source, self.target, upgrade=True)
        self.assertEqual(path.read_text(), "个人修改")
        with self.assertRaises(ValueError):
            doctor(self.source, self.target)

    def test_unmanaged_directory_and_lock_are_preserved(self):
        self.target.mkdir()
        marker = self.target / "personal.txt"
        marker.write_text("保留")
        with self.assertRaisesRegex(ValueError, "非托管"):
            switch_installation(self.source, self.target, ["product-discovery"])
        self.assertEqual(marker.read_text(), "保留")
        (self.target / ".lock").write_text("已占用")
        with self.assertRaisesRegex(ValueError, "操作锁"):
            switch_installation(self.source, self.target, ["product-discovery"])
        self.assertTrue((self.target / ".lock").exists())

    def test_symlink_and_state_path_traversal_are_rejected(self):
        self.target.symlink_to(self.source, target_is_directory=True)
        with self.assertRaises(ValueError):
            switch_installation(self.source, self.target, ["product-discovery"])
        self.target.unlink()
        switch_installation(self.source, self.target, ["product-discovery"])
        (self.target / "installation.json").write_text(json.dumps({"schema_version": 1, "current": "../source", "history": []}))
        with self.assertRaises(ValueError):
            read_installation(self.target)
