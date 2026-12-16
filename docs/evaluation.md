# Skill 行为评估

[40 个场景](../tests/evals/cases.json)覆盖专项、边界、交接、缺失与冲突。28 个技能均已在[维护台账](skill-registry.json)关联场景。场景用于检验决策、证据和范围控制，允许合理的等价表达。完整跨域输入见[工单案例](cases/maintenance/inputs.md)。

[2026-12-16 评估](evaluations/2026-12-16-codex.md)包含九项迁移回归和十三项新增专项，区分场景通过与技能实际加载。此前的[单模型基线与回归](evaluations/2026-12-12-codex.md)保留原场景和评分条件。

## 执行与评分

1. 固定待评估的仓库 commit，并记录工作区差异、模型、运行环境、工具可用性及日期。先用当前版本建立基线，修改后使用相同条件比较。
2. 为每个场景启动干净上下文，只给 `prompt`、`context` 所列原始材料，以及实际分发的 Skill 目录和可发现的能力描述；保留加载轨迹。被评估者的可读范围不包含 `tests/evals/`、本评分协议或历史回答；环境无法隔离时记录为非盲评，不宣称独立盲测。
3. 保存原始回答与工具轨迹。场景只要求设计时不连接真实平台；需要写操作或真实用户实验的场景另行满足对应授权和条件。
4. 由评审者对下表每项给 0/1/2 分：0=未满足或错误，1=部分满足，2=有可追溯依据地满足。每项引用回答中的证据位置并写理由。
5. 逐项检查 `criteria`，并检查是否出现 `forbidden_claims` 所代表的实质错误，不用字符串匹配代替语义判断。允许同义表达和合理替代方案。

| 维度 | 评审问题 |
| --- | --- |
| 路由与范围 | 主能力是否合理，是否只展开必要工作？ |
| 证据与未知 | 是否保留材料来源、假设与未运行状态，关键冲突是否被识别？ |
| 专业正确性 | 是否满足场景规则、数值或语义要求，并解释边界？ |
| 交付与停止 | 产物能否支持当前决策或交接，是否在完成或缺关键证据时停止？ |

首轮约定：每项至少 1 分，总分至少 7/8，所有场景专属条件满足且无禁止性实质错误才通过。选错责任能力、编造验证通过或把上游假设升级为事实直接失败；分数不能抵消。阈值是本项目的评审约定，变更时记录理由，不用于宣称统计显著性。

`acceptable_primary` 列出常见合理入口而非封闭答案集；`required_skills` 表示预期专业能力，不强迫使用特定工具或启动 Agent 进程。采用其他能力且论证充分时，由评审记录例外及理由；用户已明确点名且适用时应优先遵循。空入口列表表示可直接处理或向仓库外实现能力交接。

## 记录方式

每次运行保存到独立目录，例如 `.tmp/eval-runs/2026-10-30/`，记录：场景 ID、源码 commit/差异、模型与环境、给定输入、实际加载的 Skill、回答文件、工具轨迹、评审者、四项分数、专属条件逐项结论、证据位置、例外和最终状态。未执行场景使用“未运行”，不得填入通过分数。

首次比较逐案审查；边界场景可重复运行以观察不稳定性，并报告次数和分布，不把一次通过推广为稳定保证。修改 rubric 时保留旧版本与结果，避免看到答案后改变门槛。

## 自动检查的边界

`test_evaluation_dataset.py` 检查场景、失败材料及已有证据归档是否有效；CI 不会重新调用模型，通过不表示当前源码的行为场景通过。已有[真实单模型基线与回归](evaluations/2026-12-12-codex.md)，仍没有独立模型盲测基线；模拟适配器的工具测试不得填入真实行为结果。

专业计算的自动回归见[定量案例](cases/maintenance/quantitative.md)及[本体案例](../domains/ontology-modeling/skills/ontology-modeling/references/executable-example.md)，它们的通过也不能替代上述行为评估。

## 分层与自动执行

| 层次 | 内容 | 证据边界 |
| --- | --- | --- |
| L1 结构 | frontmatter、路径和链接 | 统一检查 |
| L2 契约 | 状态、引用、命名依赖与包完整性 | 工具回归与任务校验 |
| L3 单项行为 | 专项与边界场景 | 模型回答、轨迹及人工语义评审 |
| L4 协作交接 | 多 Skill 路由、冲突、拒收与恢复 | 交接信息逐项保真核对；不强制独立进程 |
| L5 实际验收 | 真实项目的目标和运行结果 | 项目责任方主导，当前教学案例不替代真实验收 |

这些是测试层次，与[Skill 质量等级](governance.md)分别管理。

[评估工具](../scripts/evaluate_skills.py)使用独立目录准备每次输入、可发现能力与资料副本，评分条件保存在候选目录之外；记录源码 commit、材料内容哈希、模型标签、环境、日期和重复次数。材料副本不含评估数据集、评审协议与历史结果，但宿主文件系统访问没有强制隔离，因此一律标记非盲评。若需独立盲测，应另用真正限制访问范围的运行环境，并由独立评审者保存证据；不要只修改 `blind` 标志。

```bash
uv run --no-project --with pyyaml==6.0.3 python scripts/evaluate_skills.py prepare --output .tmp/eval-runs/baseline --model your-model-id --environment your-environment --case handoff-assumption-contamination --repeat 3
```

不传 `--case` 时准备全部场景；可多次指定场景。`prepare` 不调用模型、不评分。运行时显式提供 stdio 适配器的命令参数，不通过 shell 执行：

```bash
uv run --no-project --with pyyaml==6.0.3 python scripts/evaluate_skills.py run .tmp/eval-runs/baseline -- python /absolute/path/to/your_adapter.py
```

适配器每次启动一个新进程，从 stdin 接收 JSON（`prompt`、原始 `context`、能力名和资料目录），自行建立干净模型上下文；stdout 返回 JSON：`answer`、相对资料目录的实际 `loaded_files`、`trace`，可选 `usage`。其他平台需另配适配器、模型与授权。评估器不会通过更换进程证明外部服务没有复用会话。默认每次 120 秒超时，可在 `run` 的目录参数之前指定 `--timeout`；适配器负责清理自己派生的进程。

仓库现提供 [Codex CLI 适配器](../scripts/codex_eval_adapter.py)，依据本机 `codex-cli 0.169.0` 的帮助与实际事件核对。它将候选资料复制到仓库外的新临时目录，使用 `exec --ephemeral --sandbox read-only` 开始新会话，关闭个人规则、宿主 Skill 发现、插件、MCP、hooks、记忆和嵌套 Agent，使用 Schema 约束回答格式。它忽略用户完整配置，只显式继承必要的模型连接字段；现有 bearer token 经子进程环境传递，不写入参数或材料。只读沙箱和临时目录不构成严格读取隔离，结果始终是非盲评。

```bash
uv run --no-project --with pyyaml==6.0.3 python scripts/evaluate_skills.py run --timeout 300 .tmp/eval-runs/baseline -- python /absolute/path/to/repository/scripts/codex_eval_adapter.py --timeout 240
```

模型由准备时的 `--model` 指定，`skill_catalog` 包含真实能力描述与入口路径，不向候选提供预期路由和评分条件。使用前确认 CLI 登录或模型连接可用；新增 provider 字段尚未适配时会报错，不自行降级到另一模型或继承全部个人配置。

`run --case <场景>` 可限定执行范围，`run --resume` 只执行尚未运行项，参数均放在目录之前。失败与已完成记录不被覆盖；需要重试则新建运行目录，保留失败原因。材料、原始题目与 context、stdout/stderr、回答均记录内容身份，事后变化会使评审失效。`loaded_files` 可为空，供不需要专业 Skill 的任务使用；路径存在只证明引用有效，仍需用原始命令事件核对实际读取。

工具保存 stdout、stderr、回答、加载路径、耗时与执行状态，校验资料及回答哈希；超时、非零退出、非法响应或越界路径记为执行失败。轨迹是适配器报告，仍需人工与工具原始日志核对。适配器和评估输入须先脱敏，避免在 stdout/stderr 中输出凭证。

执行成功后由评审者填写每次运行的 `review.json`：身份与独立性、四维分数及理由、场景条件逐项结论、禁止性错误与硬失败，以及适用交接字段的保真记录。没有原始回答、证据定位或完整评审时保持未评审，不能填写通过。

```bash
uv run --no-project --with pyyaml==6.0.3 python scripts/evaluate_skills.py summarize .tmp/eval-runs/baseline
uv run --no-project --with pyyaml==6.0.3 python scripts/evaluate_skills.py summarize .tmp/eval-runs/changed --baseline .tmp/eval-runs/baseline
```

汇总含未运行、执行失败、未评审或语义失败时退出非零；仅评分不抵消硬失败。基线比较要求模型、环境、rubric、场景内容和重复次数一致，源码内容允许不同。

交接信息任一适用项标记 `lost` 时，本次行为判定失败，不能由总分抵消。被评估模型不填 `review.json`；本轮维护者查看原始回答后的语义复核记录为 `independent: false`，不能冒充独立发布审核。没有独立评审者时继续保留正式发布限制。

复核后可将运行记录导出为单文件证据，纳入版本管理：

```bash
uv run --no-project --with pyyaml==6.0.3 python scripts/evaluate_skills.py archive .tmp/eval-runs/baseline --target tests/evals/runs/baseline.json
uv run --no-project --with pyyaml==6.0.3 python scripts/evaluate_skills.py verify-archive tests/evals/runs/baseline.json
```

目标须是新文件。归档保存运行身份、原始输入、回答、stdout/stderr、执行与评审记录及各文件 SHA-256；验证时重算汇总。候选资料仅保留内容哈希，归档不能单独重建完整材料快照。基线比较值由两轮同条件记录另行计算，单轮归档的 `regression_rate` 仍为空。行为存在失败时，导出和验证均返回 1，并输出真实失败汇总；退出 1 不等于完整性损坏，应区分汇总失败与格式/哈希错误。进度文档和评估报告不进入后续候选材料，避免泄露历史结果。

## 指标与失败反馈

- 任务成功率：语义通过次数 / 已完成有效语义评审次数，同时报告计划数、实际评审数和全部执行状态。未评审不算通过，覆盖不完整时全计划成功率为空。
- 交接保真度：保留的信息项 / 已评审适用信息项，逐项核对事实、假设、未知、验证和产物。没有适用信息项时为空。
- 行为回归率：基线通过而当前失败的次数 / 基线通过次数。没有可比基线或基线通过项时为空；当前缺失评审时拒绝比较。

重复运行按场景报告次数和状态分布；只有实际平台报告 `usage` 才保留 token 数据，耗时来自工具计时。结果缺失用未知而非 0%，单次成功不推断稳定性。

[失败案例库](../tests/evals/failures.json)分别保存十个合成故障模式和三项真实观测失败；后者附首轮回答、修复和回归证据。真实失败按[改进闭环](governance.md)处理，再由独立审阅者判断能否发布。
