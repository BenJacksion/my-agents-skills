"""读取维护台账、解析命名依赖和包内资料闭包；不推断未声明的语义兼容性。"""

import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import unquote, urlsplit

import yaml

try:
    from .validate_repo import LINK, REFERENCE, UniqueKeyLoader, capability_roots, prose
except ImportError:
    from validate_repo import LINK, REFERENCE, UniqueKeyLoader, capability_roots, prose


REGISTRY = Path("docs/skill-registry.json")
VERSION = re.compile(r"\d+\.\d+\.\d+")


def skill_metadata(root):
    root = Path(root).resolve()
    result = {}
    for domain in capability_roots(Path(root)):
        for path in sorted(domain.glob("skills/*/SKILL.md")):
            text = path.read_text(encoding="utf-8")
            match = re.match(r"\A---\n(.*?)\n---", text, re.S)
            if not match:
                raise ValueError(f"缺少 frontmatter：{path}")
            data = yaml.load(match[1], Loader=UniqueKeyLoader)
            result[path.parent.name] = {**data, "path": path.parent.relative_to(root)}
    return result


def registry(root):
    data = json.loads((Path(root) / REGISTRY).read_text(encoding="utf-8"))
    if data.get("schema_version") != 1 or not isinstance(data.get("skills"), dict):
        raise ValueError("不支持的维护台账版本")
    return data["skills"]


def dependency_order(entries, names):
    """有向依赖先于消费者输出；环路报错，不用递归重试掩盖矛盾。"""
    ordered, active, visited = [], [], set()

    def visit(name):
        if name not in entries:
            raise ValueError(f"未知 Skill：{name}")
        if name in active:
            raise ValueError(f"依赖循环：{' -> '.join(active + [name])}")
        if name in visited:
            return
        active.append(name)
        for dependency, version in sorted(entries[name]["required_skills"].items()):
            visit(dependency)
            if entries[dependency]["version"] != version:
                raise ValueError(f"{name} 需要 {dependency}=={version}")
        active.pop()
        visited.add(name)
        ordered.append(name)

    for name in names:
        visit(name)
    return ordered


def local_references(root, path):
    root, path = Path(root).resolve(), Path(path).resolve()
    original = path.read_text(encoding="utf-8")
    text = prose(original)
    targets = [match[1] or match[2] for pattern in (LINK, REFERENCE) for match in pattern.finditer(text)]
    # 来源元数据中的裸相对路径也属于分发依赖，不能只检查 Markdown 链接。
    frontmatter = re.match(r"\A---\n(.*?)\n---", original, re.S)
    if frontmatter:
        targets.extend(re.findall(r"(?:\.\./)+[A-Za-z0-9_./-]+\.(?:md|json|yaml|py)", frontmatter[1]))
    result = set()
    for target in targets:
        url = urlsplit(target)
        if url.scheme or url.netloc or not url.path:
            continue
        raw = path.parent / unquote(url.path)
        if any(parent.is_symlink() for parent in (raw, *raw.parents) if parent.is_relative_to(root)):
            raise ValueError("分发资料不能引用符号链接")
        dest = raw.resolve()
        if not dest.is_relative_to(root) or not dest.exists():
            raise ValueError(f"引用不存在或越界：{path.relative_to(root)} -> {target}")
        result.add(dest)
    return result


def dependency_files(root, names):
    root = Path(root).resolve()
    entries, metadata = registry(root), skill_metadata(root)
    selected, pending, visited = set(), [], set()

    def add_skill(name):
        for dependency in dependency_order(entries, [name]):
            if dependency not in selected:
                selected.add(dependency)
                pending.append(root / metadata[dependency]["path"])
                pending.extend(root / path for path in entries[dependency]["resources"])

    for name in names:
        add_skill(name)
    while pending:
        path = pending.pop()
        if any(parent.is_symlink() for parent in (path, *path.parents) if parent.is_relative_to(root)):
            raise ValueError(f"闭包资源不能为符号链接：{path}")
        path = path.resolve()
        if not path.is_relative_to(root) or not path.exists():
            raise ValueError(f"闭包资源不存在、越界或为符号链接：{path}")
        if path.is_dir():
            pending.extend(p for p in path.iterdir() if p.name not in {"__pycache__", ".DS_Store"} and not p.name.startswith("."))
            continue
        if path in visited:
            continue
        visited.add(path)
        for name, data in metadata.items():
            if path.is_relative_to(root / data["path"]):
                add_skill(name)
        if path.suffix == ".md":
            pending.extend(local_references(root, path) - visited)
    return sorted(path.relative_to(root) for path in visited), sorted(selected)


def validate_registry(root):
    root = Path(root).resolve()
    if not (root / REGISTRY).exists():
        if (root / "orchestration/contracts/task.schema.json").exists():
            return ["维护台账：缺少 docs/skill-registry.json"]
        return []  # 保留最小测试仓库及旧包的兼容性；正式仓库由回归用例检查台账存在。
    try:
        entries, metadata = registry(root), skill_metadata(root)
        if entries.keys() != metadata.keys():
            raise ValueError("维护台账与实际 Skill 清单不一致")
        cases = json.loads((root / "tests/evals/cases.json").read_text(encoding="utf-8"))
        case_ids = {case["id"] for case in cases}
        for name, item in entries.items():
            required = {"version", "status", "quality", "owner", "source", "last_reviewed", "compatibility",
                        "eval_suite", "required_skills", "optional_skills", "resources", "replacement", "quality_evidence"}
            if item.keys() != required:
                raise ValueError(f"{name} 管理字段不一致")
            if not VERSION.fullmatch(item["version"]) or item["version"] != metadata[name].get("metadata", {}).get("version"):
                raise ValueError(f"{name} 版本与 Skill 不一致")
            if item["status"] not in {"draft", "review", "test", "stable", "deprecated", "archived"}:
                raise ValueError(f"{name} 生命周期无效")
            if item["owner"] is not None and (not isinstance(item["owner"], str) or not item["owner"].strip()):
                raise ValueError(f"{name} 责任人无效")
            if item["last_reviewed"] is not None:
                date.fromisoformat(item["last_reviewed"])
            if item["quality"] not in {"unassessed", "L0", "L1", "L2", "L3", "L4"}:
                raise ValueError(f"{name} 质量等级无效")
            if item["status"] == "stable" and not (item["owner"] and item["last_reviewed"] and item["quality_evidence"]):
                raise ValueError(f"{name} 正式发布缺少责任人与评审证据")
            if item["quality"] in {"L3", "L4"} and not item["quality_evidence"]:
                raise ValueError(f"{name} 高质量等级缺少评估证据")
            if item["status"] in {"deprecated", "archived"} and not item["quality_evidence"]:
                raise ValueError(f"{name} 弃用或归档缺少迁移记录")
            if item["replacement"] is not None and (item["replacement"] not in entries or item["replacement"] == name):
                raise ValueError(f"{name} 替代 Skill 无效")
            if not isinstance(item["compatibility"], dict) or item["compatibility"].get("task_contract") != 1:
                raise ValueError(f"{name} 契约兼容版本无效")
            if not set(item["eval_suite"]) <= case_ids or not set(item["optional_skills"]) <= entries.keys():
                raise ValueError(f"{name} 引用未知评估场景或可选能力")
            for relative in [item["source"], *item["resources"], *item["quality_evidence"]]:
                dest = (root / relative).resolve()
                if not dest.is_relative_to(root) or not dest.exists():
                    raise ValueError(f"{name} 管理资料不存在或越界：{relative}")
        dependency_order(entries, sorted(entries))
        return []
    except (ValueError, OSError, KeyError, TypeError, AttributeError, yaml.YAMLError) as exc:
        return [f"维护台账：{exc}"]
