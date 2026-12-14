# 软件工程流程能力目录

本目录把仓库现有的 28 个 Skills 和 14 个 Agents 映射到软件工程生命周期。它是路由表，不复制各能力域的详细方法。

## 阶段与 Skills

| 阶段 | 推荐 Skills | 主要产物 |
| --- | --- | --- |
| S0 任务受理 | `software-engineering-process` | 问题分类、当前阶段、范围、决策人和成功标准 |
| S0-S8 元技能调度 | `skill-orchestration` | Skill/Agent 选择、依赖顺序、交接状态、质量门和回退 |
| S0-S8 任务执行规范 | `engineering-task-discipline` | 假设澄清、最小修改、验证证据和中文交付 |
| S1 产品发现与决策 | `product-thinking`、`product-discovery`、`product-outcomes-metrics`、`product-assumption-testing`、`product-strategy-prioritization` | 用户问题、机会、结果、假设、实验和优先级 |
| S2 系统理解与治理 | `system-thinking-emergence`、`architecture-analysis-mapping`、`architecture-strategy-governance` | 系统边界、实体关系、利益相关者、价值、约束和现状映射 |
| S2/S4/S7-S8 语义与本体专项 | `ontology-modeling` | 能力问题、共享词汇、身份/关系/规则、数据映射、语义验证和版本演进 |
| S3 系统概念与架构决策 | `complex-system-architecture`、`architecture-concept-development`、`complexity-decomposition`、`architecture-decision-optimization` | 无关方案功能、多个概念、复杂度账本、决策和权衡空间 |
| S4 企业应用架构 | `enterprise-application-architecture`、`domain-application-modeling`、`application-five-views`、`evolutionary-architecture-modernization` | 用例、领域、接口、数据/存储、开发、运行、物理五视图、目标/过渡架构 |
| S4 分布式与平台专项 | `distributed-application-architecture`、`cloud-native-delivery`、`data-platform-architecture` | 分布式机制、物理拓扑、云交付、数据血缘/API、平台治理方案 |
| S5 软件结构与项目设计 | `architecture-way`、`volatility-decomposition`、`composable-architecture`、`project-design` | 易变性边界、服务契约、项目网络、关键路径、时间/成本/风险选项 |
| S6 实现与集成 | 项目工程团队执行，`engineering-task-discipline` 约束变更与验证 | 代码变更、测试与集成结果、未验证项 |
| S5/S7 架构验证 | `architecture-validation` | 关键行为、契约、质量属性、架构和项目设计的验证证据 |
| S7/S8 结果与反馈 | `product-outcomes-metrics`、`product-assumption-testing`、`evolutionary-architecture-modernization`、`project-design` | 发布结果、实验反馈、剩余风险、架构复审和下一轮计划 |

所有现有 Skill 的覆盖情况：

- 产品思维：5 个，覆盖 S1、S7、S8；
- 系统架构：7 个，覆盖 S2、S3；
- 《架构之道：软件构建的设计方法》：5 个，覆盖 S5、S7、S8；
- 企业应用架构：7 个，覆盖 S4、S7、S8；
- 本体建模：1 个，作为 S2、S4、S7-S8 的语义专项能力；
- 元技能调度：1 个，负责跨 Skill 的选择、依赖编排和交接；
- 流程编排：1 个，负责 S0 和跨阶段路由。
- 执行规范：1 个，约束跨阶段的澄清、修改和验证方式。

## 阶段与 Agents

| Agent | 所属能力域 | 生命周期责任 |
| --- | --- | --- |
| `software-engineering-orchestrator` | 项目级流程 | 识别阶段、编排主 Agent、维护跨阶段状态和回退 |
| `product-thinking-lead` | 产品思维 | S1 产品发现、结果、实验和优先级 |
| `system-architecture-orchestrator` | 系统架构 | S2-S3 系统理解、概念、分解和决策 |
| `system-explorer` | 系统架构 | S2 实体、关系、边界、涌现和失效 |
| `architecture-governor` | 系统架构 | S2 利益相关者、约束、目标和治理 |
| `architecture-analyst` | 系统架构 | S2 既有系统形式、功能、接口和映射 |
| `complex-system-architect` | 系统架构 | S3 系统级架构综合和质量门 |
| `concept-architect` | 系统架构 | S3 候选概念和多层架构 |
| `complexity-manager` | 系统架构 | S3 复杂度、分解平面和模块边界 |
| `decision-analyst` | 系统架构 | S3 决策、权衡、敏感度和优化 |
| `enterprise-application-architect` | 企业应用架构 | S4 企业应用架构总编排 |
| `application-design-architect` | 企业应用架构 | S4 用例、领域、数据和五视图 |
| `distributed-data-architect` | 企业应用架构 | S4 分布式、云交付和数据平台 |
| `architecture-way-lead` | 《架构之道：软件构建的设计方法》 | S5 软件结构、组合、验证和项目设计 |

## 路由规则

1. 用户已明确点名专项 Skill 时直接调用；只有跨阶段、存在交接依赖或无法确定主阶段时，才进入流程总入口。
2. 确定要解决的用户问题、目标指标或产品优先级，进入 S1。已有上线结果需要复盘时，进入 S8。
3. 解释现有系统如何运作、边界在哪里、哪些关系影响整体行为，进入 S2。
4. 生成或比较候选系统方案、分析分解方式与复杂度，进入 S3。
5. 把业务用例落实到应用职责、数据归属、运行和部署结构，进入 S4。
6. 根据变化原因划分服务边界、设计契约，或估算交付工期、成本与风险，进入 S5。
7. 修改代码、编写测试或集成已有设计，进入 S6。根据验证证据判断架构是否满足要求或能否发布，进入 S7。根据运行反馈调整方案，进入 S8。
8. 用户要求共享词汇、概念/对象身份、关系、规则归属、RDF/OWL/SHACL、Foundry 对象/链接/行动或跨模型映射：按问题所在阶段接入 `ontology-modeling`；语义边界问题偏 S2，领域/数据/应用模型偏 S4，验证和漂移偏 S7/S8。
9. 如果问题跨越多个阶段，由 `software-engineering-orchestrator` 选择一个主阶段，其他阶段只提供必要输入，不并行生成完整方案。

## 非覆盖范围

本仓库目前没有独立的编码实现、测试工程、发布工程和生产运维 Skills/Agents。S6 的代码、测试、集成和生产变更由实际工程团队执行；本流程层只提供：

- 可实现的架构约束；
- 可追溯的项目活动；
- 验证场景和通过条件；
- 发布风险和复审触发器。

这是一项覆盖说明，不是待办占位；后续只有在存在稳定方法来源和真实使用需求时，才新增对应能力。
