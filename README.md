# Portable Context Engine

Portable Context Engine 是一个厂商无关的 Context Engineering 最小实现。它把规则、领域知识、工作流程、交付物规范、项目状态和证据拆成可组合组件，再按任务组装成一次性的 Context Packet。

它解决的不是“如何写一个更长的提示词”，而是：

- 在正确场景加载正确 Context；
- 隔离工作、个人创作和个人探索；
- 让规则具有来源、状态、范围和生命周期；
- 在文档修改后判断是否需要沉淀长期规则；
- 将同一套 Context 迁移到不同 AI 产品。

## 核心原则

1. **分开治理，统一调度**：一个 Pack 只属于一个 Space。
2. **按需组装**：不把所有规则一次性塞给模型。
3. **来源可追溯**：规则和事实必须能够回到 Evidence。
4. **候选先于提升**：一次任务中的变化不能自动覆盖正式规则。
5. **生成物不是源文件**：Context Packet 可以重建，组件才是规范源。
6. **工具与内容分离**：Engine 可以公开，敏感 Context Pack 独立保存。

## Context 模型

```text
Context Packet
= Space
+ Policy
+ Domain
+ Workflow
+ Artifact
+ Quality Gate
+ Project Overlay
+ Runtime Request
+ Evidence
```

各层的执行职责见 [Context 层级](docs/context-layers.md)，整体设计见 [架构说明](docs/architecture.md)。

## 快速开始

环境要求：Python 3.10+，不依赖第三方包。

```bash
git clone https://github.com/xuenerissa-png/portable-context-engine.git
cd portable-context-engine

# 校验脱敏示例 Pack
python3 context_engine.py validate --pack examples/demo-work-pack

# 查看组件
python3 context_engine.py inspect --pack examples/demo-work-pack

# 组装 Context Packet
python3 context_engine.py assemble \
  --pack examples/demo-work-pack \
  --profile product-requirement

# 执行结构评测
python3 context_engine.py evaluate \
  --pack examples/demo-work-pack \
  --suite product-requirement
```

默认输出：

```text
examples/demo-work-pack/build/product-requirement/CONTEXT.md
```

## 文档修改后的 Context 反馈

当一次文档修改暴露了可能长期复用的新规则时，先记录候选：

```bash
python3 context_engine.py capture-change \
  --pack examples/demo-work-pack \
  --summary "所有需求文档封面增加密级字段" \
  --source "用户在本次修改中明确提出" \
  --layer artifact \
  --rationale "适用于同类交付物，而非当前单一文档" \
  --authority user-confirmed

python3 context_engine.py review-queue --pack examples/demo-work-pack
```

正式组件不会被自动修改。候选的判断、确认和提升流程见 [变更治理](docs/change-governance.md)。

## 目录结构

```text
portable-context-engine/
├── context_engine.py                 # 校验、组装、评测与候选记录
├── context-registry.example.json     # 多 Space 本地注册表示例
├── schema/
│   └── component.schema.json
├── docs/
│   ├── architecture.md
│   ├── context-layers.md
│   └── change-governance.md
└── examples/
    └── demo-work-pack/
```

## 命令

| 命令 | 作用 |
|---|---|
| `validate` | 校验 Pack、组件、Profile、Evidence、评测和候选记录 |
| `inspect` | 查看 Pack 内的组件及状态 |
| `assemble` | 按 Profile 组装 Context Packet |
| `evaluate` | 执行结构与空间边界评测 |
| `capture-change` | 记录文档修改产生的 Context 候选 |
| `review-queue` | 查看候选变更队列 |

## 安全边界

- 不要把不同 Space 的内容放在同一个 Pack。
- 不要把 token、cookie、账号信息或绝对路径写入组件。
- 原始合同、客户资料、公司制度等应保留在批准的位置，通过 Evidence Registry 引用。
- 公开仓库只应包含 Engine、Schema、文档和脱敏示例。
- 跨 Space 使用必须显式导出、脱敏和审核。

## 当前状态

这是一个可运行的 MVP，已经实现组件校验、Profile 组装、证据指纹检查、空间隔离检查和 Context 变更候选队列。产品适配器、自动路由、语义检索和正式审批流仍属于后续能力。
