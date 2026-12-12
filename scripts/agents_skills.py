"""本地资料包管理：显式目标、不可变快照、原子指针与可检查的回滚。"""

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

try:
    from .bundle_skills import MANIFEST, ROOT, build_bundle, verify_bundle
    from .skill_registry import dependency_files, dependency_order, registry, validate_registry
except ImportError:
    from bundle_skills import MANIFEST, ROOT, build_bundle, verify_bundle
    from skill_registry import dependency_files, dependency_order, registry, validate_registry


STATE = "installation.json"


def atomic_json(path, data):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def read_installation(target):
    target = Path(target)
    if target.is_symlink() or (target / STATE).is_symlink():
        raise ValueError("安装目标或状态不能是符号链接")
    state = json.loads((target / STATE).read_text(encoding="utf-8"))
    if state.get("schema_version") != 1 or not isinstance(state.get("history"), list):
        raise ValueError("不支持的安装状态")
    ids = [state.get("current"), *state["history"]]
    if any(item is not None and (not isinstance(item, str) or not re.fullmatch(r"[a-f0-9]{64}", item)) for item in ids):
        raise ValueError("安装状态包含非法快照标识")
    if any(item is None for item in state["history"]):
        raise ValueError("历史快照不能是空值")
    return state


def release_path(target, identity):
    path = Path(target) / "releases" / identity
    if (Path(target) / "releases").is_symlink() or path.is_symlink():
        raise ValueError("快照目录不能是符号链接")
    return path


def checked_release(target, identity):
    path = release_path(target, identity)
    manifest = verify_bundle(path)
    if hashlib.sha256((path / MANIFEST).read_bytes()).hexdigest() != identity:
        raise ValueError("快照清单身份已改变")
    return manifest


@contextmanager
def installation_lock(target, initialize=False):
    target = Path(target)
    if target.is_symlink():
        raise ValueError("安装目标不能是符号链接")
    if initialize and not target.exists():
        target.mkdir(parents=True)
    if not target.is_dir():
        raise ValueError("安装目标不存在")
    # 排他锁覆盖状态读取、核对和切换；旧锁不会自动删除，避免覆盖仍运行的操作。
    lock = target / ".lock"
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise ValueError("目标有未结束的操作锁，请核对运行进程") from exc
    try:
        os.close(descriptor)
        if not (target / STATE).exists():
            if not initialize or set(target.iterdir()) != {lock}:
                raise ValueError("拒绝接管已有的非托管目录")
            atomic_json(target / STATE, {"schema_version": 1, "current": None, "history": []})
        yield read_installation(target)
    finally:
        lock.unlink()


def switch_installation(source, target, names=None, upgrade=False):
    target = Path(target).absolute()
    source = Path(source).resolve()
    if source == target.resolve() or source.is_relative_to(target.resolve()):
        raise ValueError("安装目标不能包含源码目录")
    with installation_lock(target, initialize=not upgrade) as state:
        current = state["current"]
        if upgrade:
            if current is None:
                raise ValueError("没有可升级的安装")
            names = checked_release(target, current)["requested"]
        elif current is not None:
            raise ValueError("目标已安装，请使用 upgrade")
        if not names:
            raise ValueError("至少指定一个 Skill")
        # 构建失败和内容不兼容时保留原指针，包内代码从不由安装命令执行。
        with tempfile.TemporaryDirectory(prefix=".skill-build-", dir=target) as temporary:
            candidate = Path(temporary) / "bundle"
            build_bundle(source, candidate, "selection", names)
            identity = hashlib.sha256((candidate / MANIFEST).read_bytes()).hexdigest()
            destination = release_path(target, identity)
            destination.parent.mkdir(exist_ok=True)
            if destination.exists():
                checked_release(target, identity)
            else:
                candidate.replace(destination)
        if identity != current:
            if current is not None:
                state["history"].append(current)
            state["current"] = identity
            atomic_json(target / STATE, state)
        return {"current": identity, "path": str(destination), "changed": identity != current}


def rollback(target):
    target = Path(target)
    with installation_lock(target) as state:
        if not state["history"]:
            raise ValueError("没有可回滚的历史快照")
        checked_release(target, state["current"])
        identity = state["history"][-1]
        checked_release(target, identity)
        state["history"].pop()
        state["current"] = identity
        atomic_json(target / STATE, state)
        return {"current": identity, "path": str(release_path(target, identity))}


def doctor(source, target=None):
    errors = validate_registry(source)
    if errors:
        raise ValueError("\n".join(errors))
    entries = registry(source)
    dependency_order(entries, entries)
    dependency_files(source, list(entries))
    if target is not None:
        if (Path(target) / ".lock").exists():
            raise ValueError("目标正在变更，暂不读取")
        state = read_installation(target)
        for identity in set([state["current"], *state["history"]]) - {None}:
            checked_release(target, identity)
    return {"status": "passed", "skills": len(entries), "scope": "依赖与快照完整性；不代表模型兼容或行为通过"}


def outdated(source, target):
    state = read_installation(target)
    if state["current"] is None:
        raise ValueError("没有可比较的安装")
    installed = checked_release(target, state["current"])
    with tempfile.TemporaryDirectory(prefix="skills-compare-") as temporary:
        candidate = build_bundle(source, Path(temporary) / "bundle", "selection", installed["requested"])
    return {"outdated": candidate != installed, "requested": installed["requested"],
            "scope": "当前显式源码目录；不查询网络或远端版本"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    deps = commands.add_parser("deps")
    deps.add_argument("skills", nargs="+")
    install = commands.add_parser("install")
    install.add_argument("skills", nargs="+")
    for name in ("upgrade", "rollback", "outdated", "doctor"):
        command = commands.add_parser(name)
        command.add_argument("--target", type=Path, required=name != "doctor")
    install.add_argument("--target", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "list":
            result = registry(args.source)
        elif args.command == "deps":
            files, skills = dependency_files(args.source, args.skills)
            result = {"skills": skills, "files": [str(path) for path in files],
                      "optional": {name: registry(args.source)[name]["optional_skills"] for name in skills}}
        elif args.command in {"install", "upgrade"}:
            result = switch_installation(args.source, args.target, getattr(args, "skills", None), args.command == "upgrade")
        elif args.command == "rollback":
            result = rollback(args.target)
        elif args.command == "outdated":
            result = outdated(args.source, args.target)
        else:
            result = doctor(args.source, args.target)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(1, f"操作失败：{exc}\n")


if __name__ == "__main__":
    main()
