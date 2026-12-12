# 任务与条件路由契约

本目录是[共享状态](../agent-contracts.md)的可校验最小投影，不替代专业产物，也不要求单项任务填写完整生命周期。需持久化跨轮状态或跨能力交接时使用 [task.schema.json](task.schema.json)；`$defs/handoff`、`$defs/evidence` 和 `$defs/decision` 复用同一版本，避免维护四套重复定义。

## 状态与证据

- `task` 保存目标、修订、责任角色、范围约束、成功标准和停止条件；专业结论保存在 `deliverables` 引用的文件内。
- 事实必须引用已核验的 `evidence`。`passed` 只表示在 `scope` 内完成所述核验；用户陈述、教学样例或专家判断不能因此扩大为真实业务结果。
- 假设与未知分别保留责任人和验证/解决条件。决策可依赖假设，但必须显式引用，不会把它变成事实。
- 验证状态为 `passed`、`failed`、`not_run`、`not_applicable`；后三者须说明原因。任务完成要求每项成功标准均有通过证据，未运行项不能抵消。
- 交接先 `proposed`，接收方核对产物、全部假设/未知和验证状态后才能 `accepted`，缺输入则 `rejected` 并记录原因。接收不代表所有专业验证已经通过。

`planned → in_progress ↔ waiting → cancelled`；`in_progress` 还可进入 `completed`，`planned` 可取消。终态只允许保持原状态；用户改变目标、范围或标准时增加 `revision`、回到 `in_progress`，重审受影响证据并重新交接。使用 `--previous` 核对前后态；只校验单个快照无法证明转换历史。

```bash
uv run --no-project --with pyyaml==6.0.3 python scripts/task_state.py docs/cases/workflow/task.yaml
```

脚本只实现此 Schema 使用的结构关键词，不是通用 JSON Schema 引擎；只接受本地 `$defs`，不访问网络。它校验引用和状态一致性，不能判断证据真假、产物是否实际满足专业要求或接收方身份。

## 条件路由与回退

`skill-orchestration` 选择能力与依赖，`software-engineering-process` 判断阶段和质量门，专业 Skill 交付方法产物，`engineering-task-discipline` 约束所有变更。每次只由一个责任方收敛。

| 条件 | 动作 | 验证或停止条件 |
| --- | --- | --- |
| 已点名且适用的单项能力 | 直接执行，跳过调度图 | 满足当前成功标准即停止 |
| 已有需求、系统上下文或架构产物 | 检查来源、适用范围和验证状态后复用 | 只补缺口，不按阶段重做 |
| 缺少会改变方向的输入或存在责任冲突 | 转为 `waiting`，集中澄清 | 不把候选判断写成已接受决策 |
| 下游接收失败 | 记录拒绝原因，回到提供该输入的最小节点 | 接收方重新核对后再交接 |
| 项目计划或验证发现架构缺陷 | 回退受影响架构节点 | 保留未变的目标和合格产物 |
| 用户改变目标或范围 | 增加修订，取消过时节点，重审证据 | 不沿用旧目标的完成结论 |
| 同一节点未获得新证据 | 消耗一次 `attempt`，记录 `return_reason` | 超过显式 `max_attempts` 则等待澄清或取消；禁止原样无限重试 |
| 全部成功标准有证据、产物可交付 | 完成当前任务 | 后续建议不自动变成新增任务 |

并行只用于互不依赖的证据收集。能力清单与交接文档不构成启动独立 Agent 进程的授权。
