"""校验任务结构、证据引用与交接状态；不执行任务或把材料真实性视为已证明。"""

import argparse
import json
from pathlib import Path

import yaml

try:
    from .validate_repo import UniqueKeyLoader
except ImportError:
    from validate_repo import UniqueKeyLoader


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "orchestration/contracts/task.schema.json"
TRANSITIONS = {
    "planned": {"planned", "in_progress", "cancelled"},
    "in_progress": {"in_progress", "waiting", "completed", "cancelled"},
    "waiting": {"waiting", "in_progress", "cancelled"},
    "completed": {"completed"},
    "cancelled": {"cancelled"},
}


def load(path):
    return yaml.load(Path(path).read_text(encoding="utf-8"), Loader=UniqueKeyLoader)


def shape_errors(value, schema, definitions=None, location="$"):
    """仅支持本地契约用到的 JSON Schema 子集，拒绝未知关键词和远端引用。"""
    definitions = definitions or schema.get("$defs", {})
    supported = {"$schema", "$defs", "$ref", "title", "description", "type", "required",
                 "properties", "additionalProperties", "items", "enum", "minItems", "minLength", "minimum"}
    if schema.keys() - supported:
        raise ValueError(f"契约包含不支持的关键词：{schema.keys() - supported}")
    if "$ref" in schema:
        prefix = "#/$defs/"
        if not schema["$ref"].startswith(prefix):
            raise ValueError("契约只允许本地 $defs 引用")
        return shape_errors(value, definitions[schema["$ref"][len(prefix):]], definitions, location)
    kinds = {"object": dict, "array": list, "string": str, "integer": int, "boolean": bool}
    kind = schema.get("type")
    if kind and (type(value) is not kinds[kind]):
        return [f"{location}: 应为 {kind}"]
    errors = []
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{location}: 值不在允许集合内")
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{location}: 缺少 {key}")
        for key, item in value.items():
            if key in properties:
                errors.extend(shape_errors(item, properties[key], definitions, f"{location}.{key}"))
            elif schema.get("additionalProperties") is False:
                errors.append(f"{location}: 未知字段 {key}")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{location}: 条目不足")
        for index, item in enumerate(value):
            errors.extend(shape_errors(item, schema.get("items", {}), definitions, f"{location}[{index}]"))
    if isinstance(value, str) and len(value.strip()) < schema.get("minLength", 0):
        errors.append(f"{location}: 字符串为空或过短")
    if type(value) is int and value < schema.get("minimum", value):
        errors.append(f"{location}: 数值过小")
    return errors


def requires_handoff(state):
    # 已有 v1 快照没有显式开关，按是否记录交接判断。
    return state["task"].get("requires_handoff", "handoff" in state)


def retry_errors(previous, state):
    """调用方已确认修订相同。快照能核对新增记录，实际授权和证据相关性仍需复核。"""
    old, current = previous.get("workflow"), state.get("workflow")
    if not old:
        return []
    if not current:
        return [] if state["task"]["status"] == "cancelled" else ["同一修订不能移除已有重试记录"]
    if current["node"] != old["node"]:
        return []
    increased = current["max_attempts"] > old["max_attempts"]
    if not increased and current["attempt"] >= old["attempt"]:
        return []
    if not current["return_reason"].strip():
        return ["恢复重试或增加预算需记录依据"]

    # 换编号或重新排列同一份证据不构成新的观察。
    def observation(item):
        return tuple(item[key] for key in ("source", "kind", "scope", "status", "result"))

    seen = {observation(item) for item in previous.get("evidence", [])}
    fresh = {item["id"] for item in state.get("evidence", [])
             if item["revision"] == state["task"]["revision"] and item["status"] in {"passed", "failed"}
             and observation(item) not in seen}
    previous_ids = {item["id"] for item in previous.get("evidence", [])}
    if increased and current.get("budget_approval_id") not in (fresh - previous_ids):
        return ["增加预算需引用本次新增的用户授权证据"]
    if not fresh:
        return ["同一修订和节点缺少新证据，不能重置尝试次数"]
    return []


def validate_state(state, previous=None, schema_path=SCHEMA):
    schema = json.loads(Path(schema_path).read_text(encoding="utf-8"))
    errors = shape_errors(state, schema)
    if errors:
        return errors
    groups = ("facts", "assumptions", "unknowns", "evidence", "decisions", "deliverables", "verification")
    records = {key: {item["id"]: item for item in state.get(key, [])} for key in groups}
    all_ids = [item["id"] for key in groups for item in state.get(key, [])]
    if len(all_ids) != len(set(all_ids)):
        errors.append("条目 id 必须在任务中唯一")
    if len(state["task"]["success_criteria"]) != len(set(state["task"]["success_criteria"])):
        errors.append("验收标准不能重复")

    def refs(item, field, group, required=False):
        values = item.get(field, [])
        if len(values) != len(set(values)) or not set(values) <= records[group].keys() or (required and not values):
            errors.append(f"{item.get('id', 'handoff')}: {field} 重复、缺失或引用不存在")
        return [records[group][key] for key in values if key in records[group]]

    for item in state.get("facts", []):
        for evidence in refs(item, "evidence_ids", "evidence", True):
            if evidence["status"] != "passed":
                errors.append(f"{item['id']}: 事实不能引用未通过证据")
    for item in state.get("decisions", []):
        refs(item, "evidence_ids", "evidence")
        refs(item, "assumption_ids", "assumptions")
    for item in state.get("evidence", []):
        if item["revision"] != state["task"]["revision"] and item["status"] == "passed":
            errors.append(f"{item['id']}: 通过证据不属于当前目标修订")
    for item in state.get("verification", []):
        evidence = refs(item, "evidence_ids", "evidence", item["status"] == "passed")
        if item["criterion"] not in state["task"]["success_criteria"]:
            errors.append(f"{item['id']}: 未知验收标准")
        if item["status"] == "passed" and any(e["status"] != "passed" for e in evidence):
            errors.append(f"{item['id']}: 验证通过必须引用已通过证据")
        if item["status"] != "passed" and not item.get("reason", "").strip():
            errors.append(f"{item['id']}: 未通过项需要原因")
    checks = state.get("verification", [])
    criteria = [item["criterion"] for item in checks]
    if len(criteria) != len(set(criteria)):
        errors.append("同一验收标准不能有多个当前结论")
    if state["task"]["status"] == "completed":
        if set(criteria) != set(state["task"]["success_criteria"]) or any(item["status"] != "passed" for item in checks):
            errors.append("任务完成需要所有验收标准有通过证据")
        if not state.get("deliverables"):
            errors.append("任务完成需要实际产物定位")
        if requires_handoff(state) and state.get("handoff", {}).get("status") != "accepted":
            errors.append("任务完成需要接收方确认交接")
    workflow = state.get("workflow")
    if workflow and "budget_approval_id" in workflow:
        approval = records["evidence"].get(workflow["budget_approval_id"])
        if not approval or approval["kind"] != "user_input" or approval["status"] != "passed":
            errors.append("重试预算授权须引用已核验的用户输入")
    if workflow and workflow["attempt"] > workflow["max_attempts"] and state["task"]["status"] not in {"waiting", "cancelled"}:
        errors.append("超过重试预算必须等待澄清或取消")
    handoff = state.get("handoff")
    if handoff:
        for field, group in (("deliverable_ids", "deliverables"), ("assumption_ids", "assumptions"),
                             ("unknown_ids", "unknowns"), ("verification_ids", "verification")):
            refs(handoff, field, group, field == "deliverable_ids")
        if handoff["status"] == "accepted":
            if not handoff.get("accepted_by", "").strip():
                errors.append("交接接收需要接收方记录")
            for field, group in (("assumption_ids", "assumptions"), ("unknown_ids", "unknowns"),
                                 ("verification_ids", "verification")):
                if set(handoff.get(field, [])) != records[group].keys():
                    errors.append(f"交接不能遗漏 {group}")
    if previous is not None:
        previous_errors = validate_state(previous, schema_path=schema_path)
        if previous_errors:
            return errors + [f"前态无效：{item}" for item in previous_errors]
        before, after = previous["task"], state["task"]
        if before["id"] != after["id"]:
            errors.append("不能改变任务 id")
        changed = any(before[key] != after[key] for key in ("objective", "success_criteria", "constraints"))
        if after["revision"] < before["revision"] or (changed and after["revision"] <= before["revision"]):
            errors.append("目标、范围或标准变化必须增加 revision")
        if after["revision"] == before["revision"]:
            if after["status"] not in TRANSITIONS[before["status"]]:
                errors.append("非法任务状态转换")
            if requires_handoff(previous) and not requires_handoff(state):
                errors.append("取消必需交接须增加修订")
            errors.extend(retry_errors(previous, state))
        if after["revision"] > before["revision"]:
            if after["status"] != "in_progress" or state.get("handoff", {}).get("status") == "accepted":
                errors.append("新修订必须重新执行并重新交接")
            for key in ("evidence", "verification"):
                old = {item["id"]: item for item in previous.get(key, [])}
                if any(item["status"] == "passed" and old.get(item["id"]) == item for item in state.get(key, [])):
                    errors.append("新修订不能原样继承通过结论")
    return errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument("--previous", type=Path)
    args = parser.parse_args()
    try:
        problems = validate_state(load(args.state), load(args.previous) if args.previous else None)
        if problems:
            raise ValueError("\n".join(problems))
        print("任务结构、证据引用与状态校验通过；证据真实性仍需评审")
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError) as exc:
        parser.exit(1, f"校验失败：{exc}\n")
