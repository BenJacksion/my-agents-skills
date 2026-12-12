"""准备评估材料、调用显式 stdio 适配器并汇总外部语义评审；不自动裁定专业行为。"""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time

try:
    from .bundle_skills import ROOT
    from .skill_registry import dependency_files, registry, skill_metadata
except ImportError:
    from bundle_skills import ROOT
    from skill_registry import dependency_files, registry, skill_metadata


DIMENSIONS = ("routing", "evidence", "correctness", "delivery")
RUBRIC = "1.0"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def load_run(output):
    output = Path(output).resolve()
    run = read(output / "run.json")
    if run.get("schema_version") != 1 or run.get("rubric") != RUBRIC:
        raise ValueError("不支持的评估记录版本")
    keys = []
    for entry in run["entries"]:
        key = entry["key"]
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*-r[0-9]{2,}", key):
            raise ValueError("评估条目路径无效")
        keys.append(key)
        if any((output / key / suffix).is_symlink() for suffix in ("", "candidate", "candidate/materials")):
            raise ValueError("评估条目不能是符号链接")
    if len(keys) != len(set(keys)):
        raise ValueError("评估条目重复")
    if any(Path(path).is_absolute() or ".." in Path(path).parts for path in run["material_hashes"]):
        raise ValueError("评估材料路径越界")
    return run


def artifact_hashes(directory):
    return {name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
            for name in ("candidate/input.json", "stdout.txt", "stderr.txt")}


def prepare(source, output, model, environment, case_ids=None, repeat=1):
    source, output = Path(source).resolve(), Path(output)
    cases = read(source / "tests/evals/cases.json")
    if case_ids:
        if not set(case_ids) <= {case["id"] for case in cases}:
            raise ValueError("未知场景")
        cases = [case for case in cases if case["id"] in case_ids]
    if not cases or repeat < 1:
        raise ValueError("至少一个场景与一次运行")
    for case in cases:
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", case["id"]):
            raise ValueError("场景标识不能用作目录")
        for relative in case["context"]:
            path = (source / relative).resolve()
            if not path.is_relative_to(source) or not path.is_file():
                raise ValueError("场景原始输入缺失或越界")
    if output.exists() or output.is_symlink():
        raise ValueError("评估输出必须是新目录")
    if output.resolve() == source or source.is_relative_to(output.resolve()):
        raise ValueError("评估输出不能包含源码")
    if output.resolve().is_relative_to(source) and output.resolve().relative_to(source).parts[0] != ".tmp":
        raise ValueError("仓库内评估输出应放在忽略的 .tmp/ 中")
    files, skills = dependency_files(source, list(registry(source)))
    # 被评估材料不包含评估 oracle、历史结果或台账中的场景关联。
    excluded = {"docs/evaluation.md", "docs/skill-registry.json", "docs/validation-results.md", "docs/changes.md", "docs/优化建议.md", "docs/optimization-progress.md"}
    files = [path for path in files if path.parts[0] not in {"tests", "scripts", ".github"}
             and str(path) not in excluded and path.parts[:2] != ("docs", "evaluations")]
    source_hashes = {str(path): hashlib.sha256((source / path).read_bytes()).hexdigest() for path in files}
    commit = subprocess.run(["git", "-C", str(source), "rev-parse", "HEAD"], capture_output=True, text=True)
    run = {"schema_version": 1, "rubric": RUBRIC, "created_at": datetime.now(timezone.utc).isoformat(),
           "model": model, "environment": environment, "source_commit": commit.stdout.strip() if commit.returncode == 0 else None,
           "source_snapshot": fingerprint(source_hashes), "material_hashes": source_hashes,
           "case_fingerprint": fingerprint(cases), "blind": False, "isolation": "not_enforced", "entries": []}
    output.mkdir(parents=True)
    metadata = {name: {"path": str(data["path"]), "description": data["description"]}
                for name, data in skill_metadata(source).items()}
    for case in cases:
        for index in range(1, repeat + 1):
            key = f"{case['id']}-r{index:02d}"
            directory = output / key
            candidate = directory / "candidate"
            materials = candidate / "materials"
            materials.mkdir(parents=True)
            for relative in files:
                dest = materials / relative
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes((source / relative).read_bytes())
            payload = {"prompt": case["prompt"], "context": [], "available_skills": skills, "skill_catalog": metadata,
                       "model": model,
                       "materials": "materials", "response_format": {"answer": "string", "loaded_files": ["相对 materials 的实际读取路径"], "trace": "string"}}
            for relative in case["context"]:
                payload["context"].append({"path": relative, "content": (source / relative).read_text(encoding="utf-8")})
            write(candidate / "input.json", payload)
            review = {"reviewer": "", "independent": False, "scores": {name: {"value": None, "evidence": "", "reason": ""} for name in DIMENSIONS},
                      "criteria": [{"criterion": value, "met": None, "evidence": ""} for value in case["criteria"]],
                      "forbidden_checks": [{"claim": value, "violated": None, "evidence": ""} for value in case["forbidden_claims"]],
                      "hard_failure": None, "hard_failure_reason": "", "handoff_checks": []}
            if case["category"] == "交接":
                review["handoff_checks"] = [{"field": field, "status": "not_reviewed", "evidence": ""} for field in ("facts", "assumptions", "unknowns", "verification", "deliverables")]
            write(directory / "review.json", review)
            write(directory / "execution.json", {"status": "not_run"})
            run["entries"].append({"key": key, "case_id": case["id"], "category": case["category"], "oracle": case,
                                   "input_hash": fingerprint(payload)})
    write(output / "run.json", run)
    return run


def execute(output, command, timeout=120, case_ids=None, resume=False):
    output = Path(output).resolve()
    run = load_run(output)
    if not command or timeout <= 0:
        raise ValueError("需要显式适配器命令和正超时")
    entries = run["entries"]
    if case_ids:
        if not set(case_ids) <= {entry["case_id"] for entry in entries}:
            raise ValueError("未知待运行场景")
        entries = [entry for entry in entries if entry["case_id"] in case_ids]
    if resume:
        entries = [entry for entry in entries if read(output / entry["key"] / "execution.json")["status"] == "not_run"]
    for entry in entries:
        directory = output / entry["key"]
        if read(directory / "execution.json")["status"] != "not_run":
            raise ValueError("保留历史执行结果；重跑请创建新评估目录")
    for entry in entries:
        directory = output / entry["key"]
        candidate = directory / "candidate"
        started = time.monotonic()
        result = {"status": "failed"}
        try:
            payload = read(candidate / "input.json")
            if entry.get("input_hash") != fingerprint(payload):
                raise ValueError("评估原始输入已改变，请创建新运行")
            for relative, expected in run["material_hashes"].items():
                path = (candidate / "materials" / relative).resolve()
                if not path.is_relative_to(candidate / "materials") or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                    raise ValueError("评估材料已改变，请创建新运行")
            process = subprocess.run(command, cwd=candidate, input=(candidate / "input.json").read_text(encoding="utf-8"),
                                     capture_output=True, text=True, timeout=timeout, check=False)
            (directory / "stderr.txt").write_text(process.stderr, encoding="utf-8")
            (directory / "stdout.txt").write_text(process.stdout, encoding="utf-8")
            if process.returncode:
                raise ValueError(f"适配器返回 {process.returncode}")
            response = json.loads(process.stdout)
            if not isinstance(response.get("answer"), str) or not response["answer"].strip():
                raise ValueError("适配器缺少 answer")
            loads = response.get("loaded_files")
            if not isinstance(loads, list) or not isinstance(response.get("trace"), str) or not response["trace"].strip():
                raise ValueError("适配器必须提供实际加载轨迹和 trace")
            for relative in loads:
                path = (candidate / "materials" / relative).resolve()
                if not path.is_relative_to(candidate / "materials") or not path.is_file():
                    raise ValueError("加载轨迹引用不存在或越界资料")
                expected = run["material_hashes"].get(relative)
                if expected != hashlib.sha256(path.read_bytes()).hexdigest():
                    raise ValueError("加载轨迹资料不属于固定快照或已改变")
            write(directory / "response.json", response)
            result = {"status": "completed", "loaded_files": loads, "usage": response.get("usage"), "response_hash": fingerprint(response),
                      "artifact_hashes": artifact_hashes(directory), "command": command}
        except (ValueError, OSError, TypeError, AttributeError, subprocess.TimeoutExpired) as exc:
            result["error"] = str(exc)
        result["elapsed_seconds"] = round(time.monotonic() - started, 3)
        write(directory / "execution.json", result)
    return summarize(output)


def review_result(entry, review):
    oracle = entry["oracle"]
    if not isinstance(review.get("reviewer"), str) or not review["reviewer"].strip() or type(review.get("independent")) is not bool:
        raise ValueError("缺少评审者或独立性记录")
    scores = review["scores"]
    if set(scores) != set(DIMENSIONS):
        raise ValueError("评分维度不一致")
    for item in scores.values():
        if type(item["value"]) is not int or item["value"] not in {0, 1, 2} or not item["evidence"].strip() or not item["reason"].strip():
            raise ValueError("缺少有效逐项评分或证据理由")
    for field, label, expected, verdict in (("criteria", "criterion", oracle["criteria"], "met"),
                                            ("forbidden_checks", "claim", oracle["forbidden_claims"], "violated")):
        if [item[label] for item in review[field]] != expected:
            raise ValueError("评审条件与原场景不一致")
        if any(type(item[verdict]) is not bool or not item["evidence"].strip() for item in review[field]):
            raise ValueError("条件未逐项评审或缺证据")
    if type(review.get("hard_failure")) is not bool:
        raise ValueError("需显式核对选错能力、编造验证和假设污染等硬失败")
    if review["hard_failure"] and not review.get("hard_failure_reason", "").strip():
        raise ValueError("硬失败缺少原因")
    handoffs = review.get("handoff_checks", [])
    expected = ["facts", "assumptions", "unknowns", "verification", "deliverables"] if entry["category"] == "交接" else []
    if [item["field"] for item in handoffs] != expected:
        raise ValueError("交接保真核对项不一致")
    if any(item["status"] not in {"preserved", "lost", "not_applicable"} or not item["evidence"].strip() for item in handoffs):
        raise ValueError("交接信息尚未评审")
    values = [item["value"] for item in scores.values()]
    passed = (min(values) >= 1 and sum(values) >= 7 and not review["hard_failure"]
              and all(item["met"] for item in review["criteria"])
              and not any(item["violated"] for item in review["forbidden_checks"])
              and not any(item["status"] == "lost" for item in handoffs))
    return {"passed": passed, "independent": review["independent"],
            "handoff_preserved": sum(item["status"] == "preserved" for item in handoffs),
            "handoff_applicable": sum(item["status"] != "not_applicable" for item in handoffs)}


def summarize(output, baseline=None):
    output = Path(output)
    run = load_run(output)
    results = {}
    preserved, applicable = 0, 0
    for entry in run["entries"]:
        directory = output / entry["key"]
        execution = read(directory / "execution.json")
        result = {"case_id": entry["case_id"], "status": execution["status"]}
        if execution["status"] == "completed":
            try:
                response = read(directory / "response.json")
                if not response.get("answer") or fingerprint(response) != execution.get("response_hash"):
                    raise ValueError("原始回答缺失或执行后已改变")
                if execution.get("artifact_hashes") != artifact_hashes(directory):
                    raise ValueError("原始输入或执行日志缺失、改变或未锁定")
                reviewed = review_result(entry, read(directory / "review.json"))
                result.update(reviewed, status="passed" if reviewed["passed"] else "failed")
                preserved += reviewed["handoff_preserved"]
                applicable += reviewed["handoff_applicable"]
            except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
                result.update(status="unreviewed", reason=str(exc))
        results[entry["key"]] = result
    counts = Counter(item["status"] for item in results.values())
    reviewed_count = sum("passed" in item for item in results.values())
    passes = counts["passed"]
    summary = {"results": results, "counts": dict(counts), "scheduled": len(results), "reviewed": reviewed_count,
               "task_success_rate": passes / reviewed_count if reviewed_count else None,
               "scheduled_success_rate": passes / len(results) if reviewed_count == len(results) else None,
               "handoff_fidelity": preserved / applicable if applicable else None,
               "handoff_units": {"preserved": preserved, "applicable": applicable},
               "regression_rate": None, "blind": False,
               "independent_reviews": sum(item.get("independent", False) for item in results.values()),
               "complete": counts["passed"] == len(results) and bool(results)}
    summary["per_case"] = {case_id: dict(Counter(item["status"] for item in results.values() if item["case_id"] == case_id))
                           for case_id in sorted({item["case_id"] for item in results.values()})}
    if baseline:
        before_run = load_run(baseline)
        for field in ("model", "environment", "rubric", "case_fingerprint"):
            if before_run[field] != run[field]:
                raise ValueError(f"基线比较条件不一致：{field}")
        before = summarize(baseline)["results"]
        if before.keys() != results.keys():
            raise ValueError("基线运行次数或场景不一致")
        old_passes = [key for key, item in before.items() if item.get("passed") is True]
        if any("passed" not in results[key] for key in old_passes):
            raise ValueError("基线通过场景尚未完成当前评审")
        summary["regression_rate"] = sum(not results[key]["passed"] for key in old_passes) / len(old_passes) if old_passes else None
    return summary


def archive(output, target):
    output, target = Path(output), Path(target)
    if target.exists() or target.is_symlink():
        raise ValueError("证据归档必须使用新文件")
    run = load_run(output)
    files = {"run.json": (output / "run.json").read_text(encoding="utf-8")}
    for entry in run["entries"]:
        for name in ("candidate/input.json", "execution.json", "review.json", "response.json", "stdout.txt", "stderr.txt"):
            path = output / entry["key"] / name
            if path.is_file():
                files[f"{entry['key']}/{name}"] = path.read_text(encoding="utf-8")
    result = {"schema_version": 1, "summary": summarize(output), "files": files,
              "sha256": {name: hashlib.sha256(value.encode()).hexdigest() for name, value in files.items()}}
    target.parent.mkdir(parents=True, exist_ok=True)
    write(target, result)
    verify_archive(target)
    return result["summary"]


def verify_archive(path):
    data = read(path)
    if data.get("schema_version") != 1 or data.get("sha256") != {
        name: hashlib.sha256(value.encode()).hexdigest() for name, value in data["files"].items()
    }:
        raise ValueError("评估证据格式或哈希不一致")
    with tempfile.TemporaryDirectory(prefix="eval-evidence-") as temporary:
        root = Path(temporary)
        (root / "run.json").write_text(data["files"]["run.json"], encoding="utf-8")
        run = load_run(root)
        allowed = {f"{entry['key']}/{name}" for entry in run["entries"]
                   for name in ("candidate/input.json", "execution.json", "review.json", "response.json", "stdout.txt", "stderr.txt")}
        if data["files"].keys() - {"run.json"} - allowed:
            raise ValueError("评估证据包含未知或越界文件")
        for name, text in data["files"].items():
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        result = summarize(root)
        if data["summary"] != result:
            raise ValueError("评估证据汇总与原始材料不一致")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    prep = modes.add_parser("prepare")
    prep.add_argument("--source", type=Path, default=ROOT)
    prep.add_argument("--output", type=Path, required=True)
    prep.add_argument("--model", required=True)
    prep.add_argument("--environment", required=True)
    prep.add_argument("--case", action="append")
    prep.add_argument("--repeat", type=int, default=1)
    run_parser = modes.add_parser("run")
    run_parser.add_argument("output", type=Path)
    run_parser.add_argument("--timeout", type=float, default=120)
    run_parser.add_argument("--case", action="append", help="只执行指定场景，参数放在目录之前")
    run_parser.add_argument("--resume", action="store_true", help="仅执行未运行项，不覆盖既有结果")
    run_parser.add_argument("command", nargs=argparse.REMAINDER)
    report = modes.add_parser("summarize")
    report.add_argument("output", type=Path)
    report.add_argument("--baseline", type=Path)
    export = modes.add_parser("archive")
    export.add_argument("output", type=Path)
    export.add_argument("--output", dest="target", type=Path, required=True)
    verify = modes.add_parser("verify-archive")
    verify.add_argument("archive", type=Path)
    args = parser.parse_args()
    try:
        if args.mode == "prepare":
            result = prepare(args.source, args.output, args.model, args.environment, args.case, args.repeat)
            print(f"已准备 {len(result['entries'])} 次评估；尚未运行，未强制隔离，不能宣称盲测")
        else:
            command = args.command if args.mode == "run" else []
            if command[:1] == ["--"]:
                command = command[1:]
            if args.mode == "run":
                result = execute(args.output, command, args.timeout, args.case, args.resume)
            elif args.mode == "archive":
                result = archive(args.output, args.target)
            elif args.mode == "verify-archive":
                result = verify_archive(args.archive)
            else:
                result = summarize(args.output, args.baseline)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            if not result["complete"]:
                parser.exit(1, "评估未全部通过：含失败、未运行或未评审项\n")
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(1, f"评估失败：{exc}\n")
