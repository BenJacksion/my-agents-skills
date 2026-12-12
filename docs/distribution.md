# 依赖与本地分发

提供完整包、独立本体包和保持仓库相对路径的按需选择包。管理工具只写显式指定的本地目标，不自动写入个人安装目录，也不配置特定运行平台。Agent 是角色文档，运行环境是否支持对应格式需要单独确认。

## 每个 Skill 的分发方式

以下兼容命令列出全部 Skill 的名称、相对路径和原有默认分发方式；按需包另用下文 `deps` 检查。目录清单从文件读取，治理字段及命名依赖由[维护台账](skill-registry.json)管理并核对。

```bash
uv run --no-project --with pyyaml==6.0.3 python scripts/bundle_skills.py --list
```

| 能力范围 | 分发方式 | 依赖与验证边界 |
| --- | --- | --- |
| `ontology-modeling` | 独立 Skill 包 | 执行参考、例子和脚本在 Skill 内；运行案例需要 uv、Python 和 Java |
| 产品思维、系统架构、企业应用架构、《架构之道》及流程 Skills | 完整仓库包 | 保留能力域研究、契约、专项 Skill 和跨域资料引用；执行时仍按需加载 |

以上默认方式继续兼容。按需选择包追踪必需命名能力、Skill 内文件、本地 Markdown 链接、来源元数据的相对路径和显式资源，并递归纳入目标文件；不按名称猜测业务依赖。来源元数据中的 `../../research.md` 相对当前 Skill 目录解释。导航链接可能扩展闭包，选择包不承诺数学上的最小体积，也不表示运行时加载所有资料。

基础校验使用 Python 3.12、PyYAML 6.0.3；定量案例仅用标准库。本体脚本固定其直接依赖并要求 Java；本次工作区运行使用 Java 17.0.12，独立目录复测使用 Java 27，均通过。CI 固定 Java 17，其他平台或版本组合没有默认通过保证。

## 构建与核对

使用尚不存在的输出目录，避免覆盖已有材料：

```bash
uv run --no-project --with pyyaml==6.0.3 python scripts/bundle_skills.py --bundle repository --output .tmp/bundles/repository
uv run --no-project --with pyyaml==6.0.3 python scripts/bundle_skills.py --bundle ontology-modeling --output .tmp/bundles/ontology-modeling
uv run --no-project --with pyyaml==6.0.3 python scripts/bundle_skills.py --verify .tmp/bundles/repository
```

[分发脚本](../scripts/bundle_skills.py)先检查源引用，再复制并生成 `bundle-manifest.json`，列出 Skill 路径、分发类型与每个文件的 SHA-256；检查缺失、修改和额外文件。哈希用于完整性比较，不是来源签名。失败返回非零；复制阶段失败时可能保留新建的未完成输出，不能当成已通过包。

完整包保留当前研究及 `source-materials/`；不复制 Git 历史、个人环境、缓存或生成目录。它是供本地核对的资料包；对外分发需明确原始资料的可分发范围，不将方法提炼与原文授权混为一谈。

干净目录中的复核命令：

```bash
cd .tmp/bundles/repository
uv run --no-project --with pyyaml==6.0.3 python scripts/validate_repo.py
uv run --no-project --with pyyaml==6.0.3 python -m unittest discover -s tests
python scripts/quantitative_examples.py
```

独立本体包内运行 `uv run --no-project scripts/verify_example.py`；完整包中的路径为 `domains/ontology-modeling/skills/ontology-modeling/scripts/verify_example.py`。完整包还应运行这个专业验证入口，静态链接通过不能代替模型运行。

## 更新与兼容

记录旧包清单和新包清单后比较新增、删除、改名与语义变化。在新目录构建并验证后再由使用者切换；不直接覆盖可能含有个人修改的安装副本。目录变化不自动改变 Skill 调用名。

本地包验证不等于模型运行平台的发现、加载和调用测试；行为与加载轨迹按[评估协议](evaluation.md)单独记录。来源及版本维护见[维护规则](maintenance.md)。

## 按需闭包与本地管理

```bash
uv run --no-project --with pyyaml==6.0.3 python scripts/agents_skills.py list
uv run --no-project --with pyyaml==6.0.3 python scripts/agents_skills.py deps product-discovery
uv run --no-project --with pyyaml==6.0.3 python scripts/bundle_skills.py --bundle selection --skill product-discovery --output .tmp/bundles/discovery
uv run --no-project --with pyyaml==6.0.3 python scripts/agents_skills.py doctor
uv run --no-project --with pyyaml==6.0.3 python scripts/agents_skills.py install product-discovery --target .tmp/installed-skills
uv run --no-project --with pyyaml==6.0.3 python scripts/agents_skills.py outdated --target .tmp/installed-skills
uv run --no-project --with pyyaml==6.0.3 python scripts/agents_skills.py upgrade --target .tmp/installed-skills
uv run --no-project --with pyyaml==6.0.3 python scripts/agents_skills.py doctor --target .tmp/installed-skills
```

`install` 可接多个 Skill 名称；构建选择包可重复 `--skill`。`deps` 同时报告条件能力，只有实际需要路由到它时才纳入安装入口。综合专业入口的必需专项会自动纳入；未知名称、循环、版本不匹配、越界引用与符号链接报错。依赖契约与兼容矩阵见[治理规则](governance.md)。

安装目标保存 `releases/<清单哈希>/` 和 `installation.json`。每个快照中的目录结构与仓库一致，`installation.json.current` 指向当前快照；使用者或运行平台自行按此路径加载，工具不修改平台全局配置。`doctor` 检查源依赖和已登记快照的内容与哈希；哈希用于完整性，不是签名。

升级根据原安装入口重新构建，完整验证后原子切换当前指针，保留旧快照。若新包无法构建、现有包被修改或有并发操作锁，保留原指针并报错；不接管非托管目录，不覆盖个人修改。`outdated` 只比较显式 `--source`（默认当前仓库）的内容，不联网检查最新版；同版本内容变化也可被发现。

有实际升级历史时，可运行：

```bash
uv run --no-project --with pyyaml==6.0.3 python scripts/agents_skills.py rollback --target .tmp/installed-skills
```

无变化升级不增加历史；无历史回滚报错。崩溃可能留下未引用快照或 `.lock`，核对进程和当前状态后由维护者清理，工具不自动删除疑似仍在运行的锁。该机制管理本地资料目录，不执行包中代码，也不代替平台安装、来源信任与资料授权核验。
