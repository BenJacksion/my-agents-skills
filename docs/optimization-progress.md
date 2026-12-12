# 优化建议实施对照

输入为[优化建议](优化建议.md)。建议中的缺陷与成熟度未直接作为事实；本轮先核对原有 28 个 Skill、14 个 Agent 和 12 个行为场景，复用现有目录与契约，不建设 Agent Runtime。

| 优先级 | 建议与本轮交付 | 验收入口 |
| --- | --- | --- |
| P0 | 单一 Schema 内复用任务、证据、决策与交接定义；不新增重复顶层规范 | [任务契约与转换规则](../orchestration/contracts/README.md)、[教学快照](cases/workflow/task.yaml)、[反例测试](../tests/test_task_state.py) |
| P0 | 已有产物复用、拒收恢复、目标修订、最小回退、重试预算 | 原有三个流程 Skill 和[条件路由表](../orchestration/contracts/README.md#条件路由与回退) |
| P0 | 增加十类故障场景与失败回归材料，记录并修复三项真实失败 | [22 个场景](../tests/evals/cases.json)、[合成与观测失败库](../tests/evals/failures.json) |
| P1 | 生命周期、质量等级、责任人、来源、版本、评审与场景关联 | [治理规则](governance.md)、[28 项维护台账](skill-registry.json)；未评审项保持未知 |
| P1 | 自主执行、现有授权、外部输入、敏感数据和停止条件 | [安全规则](security.md)及对应故障场景 |
| P1 | 多 Skill 行为与交接评审、保真度记录 | [真实评估报告](evaluations/2026-12-12-codex.md)：19/22 → 22/22，维护会话复核；独立审核未完成 |
| P1 | 必需/可选命名能力、精确版本及本地资料闭包 | [依赖工具](../scripts/skill_registry.py)和[选择包](distribution.md#按需闭包与本地管理) |
| P2 | list、deps、doctor、install、outdated、upgrade、rollback | [本地管理工具](../scripts/agents_skills.py)、[临时目录回归](../tests/test_skill_management.py) |
| P2 | 输入准备、Codex CLI 新会话、轨迹、语义评审汇总、同条件比较与证据归档 | [评估工具](../scripts/evaluate_skills.py)、[CLI 适配器](../scripts/codex_eval_adapter.py)、[工具测试](../tests/test_evaluate_skills.py) |
| P2 | 逐 Skill 兼容矩阵、失败驱动改进与独立发布审阅 | [治理与兼容](governance.md)、[维护规则](maintenance.md) |

未采用建议的额外 `contracts/`、`governance/` 顶层目录、多份安全政策文件和空测试子目录：现有流程层与文档入口可以承载。独立领域 Skill 数量保持不变。

已完成轻量工具、规则及本机 Codex CLI 两轮真实行为评估，每轮每场景一次。单轮回归通过不证明稳定性，不自动提升 28 项 Skill 的质量等级。真实业务端到端验收、独立盲测与发布审核、多环境验证、远端 CI/发布和个人安装同步仍未完成；其他模型平台需要对应适配器。模型与评审者配置属于使用时输入，不能由脚本代填。发布前仍须满足[维护阶段门](maintenance.md)。实际证据见[验证记录](validation-results.md)。
