# 变更记录

## 2026-12-16 交接验收、重试预算与专项范围

- `skill-orchestration` 1.2.2 和 `software-engineering-process` 1.1.1 区分单项交付、跨阶段交接和持久化。局部变更沿用项目规范，保留跨模块协调和验收设计入口。
- [任务契约](../orchestration/contracts/README.md) v1 增加可选字段 `task.requires_handoff` 和 `workflow.budget_approval_id`。先升级读取器。旧快照有交接时默认要求接收，未确认的历史完成记录需复核。对照前态检查重试恢复与授权，回退时恢复配套工具和快照。
- `architecture-analysis-mapping` 和 `system-thinking-emergence` 升至 1.0.2。专项裁剪同步到方法、角色和交接条件，保留完整分析要求。调用名和目录不变，精确依赖已同步。
- 合并项目通用规范，保留安全、权限和验证要求。修订局部文档路由预期并增加五项场景。既有行为成绩仅适用于原版本。

## 2026-12-16 工程任务与技能交接

engineering-task-discipline 1.1.2 收窄自动触发范围，skill-orchestration 1.2.1 按下游需要传递信息。调用名、持久化契约和安全要求保持兼容。

## 2026-12-16 按交付范围调整技能

engineering-task-discipline 1.1.1 按影响澄清。architecture-analysis-mapping 和 system-thinking-emergence 1.0.1 允许专项按需输出，保留完整分析契约。同步编排入口与依赖版本。模型行为评估未运行。

## 2026-12-12：真实模型反馈与证据归档

- 增加 Codex CLI 临时独立会话适配器，忽略完整个人配置，仅继承必要连接字段；凭据经环境传递。补齐输入与日志指纹、分批恢复、交接丢失判失败及证据归档校验。
- 同模型、环境、场景和 rubric 完成两轮 22 个场景，维护会话复核结果为 19/22 → 22/22；新增三项真实失败与修复回归记录。详情见[评估报告](evaluations/2026-12-12-codex.md)。
- `skill-orchestration` 更新为 `1.2.0`，补齐目标修订和停止恢复；`architecture-validation` 更新为 `1.1.0`，补齐重复验证的次数与分布，同步台账及必需依赖版本。
- 非盲评、非独立复核，不提升治理质量等级或宣布发布通过。

## 2026-12-12：工作流协议、治理与本地维护工具

- 按[实施对照](optimization-progress.md)推进 P0–P2，复用 `orchestration/` 与 `docs/`，新增最小任务 Schema、交接与证据语义、条件路由和状态反例。
- 增加生命周期、质量与[维护台账](skill-registry.json)，初始成熟度未评定；增加[安全规则](security.md)，不为已有授权重复确认。
- 增加命名及资料依赖闭包、选择包、本地哈希快照安装、升级失败保护与回滚，保留原有分发接口。
- 行为场景从 12 个扩到 22 个，增加十项合成失败记录和 stdio 评估工具。模拟工具测试不代表真实模型行为通过。
- 流程三个 Skill 更新到 `1.1.0`；本体 Skill 首次登记 `1.0.0`，其专业方法不变。验证与发布限制见[本轮记录](validation-results.md)。

## 2026-10-30：案例、评估、分发与维护验证

- 增加[跨域工单案例](cases/maintenance/inputs.md)与填写完整的交付样例，沿用本体案例数据，覆盖局部与跨阶段两种入口。
- 增加[行为评估协议](evaluation.md)和 12 个场景；数据集结构检查与模型行为通过率分别报告，尚未建立独立盲测基线。
- 增加[本地分发](distribution.md)：逐 Skill 分发清单、完整仓库包、独立本体包、文件哈希与包内引用检查；不改写个人安装副本。
- 增加[定量案例](cases/maintenance/quantitative.md)：CPM、资源顺序、预算过滤、帕累托与权重敏感度。
- 增加 CI 配置、工具回归和[来源/版本维护规则](maintenance.md)，保留研究证据的原日期与适用边界。

本节描述本次改动；具体源码身份以提交 commit 和工作区差异为准，分发内容以生成清单为准。验证状态见[本轮验证记录](validation-results.md)。
