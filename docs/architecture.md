# 架构说明

## 1. 目标

Portable Context Engine 将 Context 视为运行时组装的工程对象，而不是单一系统提示词。它负责选择、组合、验证和追踪 Context，但不持有不同 Space 的具体敏感内容。

## 2. 分离模型

```text
Portable Context Engine        通用工具和 Schema
        │
        ├── Work Pack          工作规则与内部知识
        ├── Creator Pack       个人定位与内容生产
        └── Exploration Vault  私人问题、笔记和假设
```

三个 Space 分开保存、分开授权、分开打包。Engine 通过本地 Registry 找到它们，但 Registry 不复制具体内容。

## 3. 运行流程

```text
用户任务
→ 识别主 Space
→ 执行权限和敏感级别检查
→ 选择 Profile
→ 解析组件依赖
→ 加载相关项目状态和 Evidence
→ 组装 Context Packet
→ AI 执行任务
→ 交付质量检查
→ Context 影响判断
→ 写回项目状态或候选队列
```

当前 MVP 从“选择 Profile”开始执行；自动 Space Router 和权限服务尚未实现。

## 4. Context Pack

每个 Pack 必须包含 `manifest.json`：

```json
{
  "schema_version": 1,
  "id": "demo-work-context",
  "space": "work",
  "classification": "internal",
  "cross_space_export": "deny_by_default",
  "component_roots": ["policies", "domains", "workflows", "artifacts", "quality-gates"],
  "evidence_registry": "evidence/registry.json",
  "change_candidates": "change-candidates"
}
```

一次组装只允许使用一个 Pack。需要跨 Space 时，先生成经过审核的中间材料，再由另一个 Space 引入。

## 5. Component

组件是最小可复用 Context 单元。它包含元数据和一个或多个 Markdown 文档：

```text
artifacts/prd-document/
├── component.json
└── specification.md
```

元数据描述组件的类型、状态、范围、敏感级别、来源和生效日期；Markdown 保存 AI 真正需要执行的内容。

## 6. Profile

Profile 不是新的知识层，而是常用组件组合：

```json
{
  "id": "product-requirement",
  "space": "work",
  "components": [
    "document-governance",
    "product-terminology",
    "requirement-workflow",
    "prd-artifact",
    "delivery-review",
    "context-impact-review"
  ]
}
```

同一个 Domain、Workflow 或 Artifact 可以被多个 Profile 复用。

## 7. Project Overlay

项目层只保存当前项目特有的信息：

- `confirmed-context.md`：已确认事实和项目口径；
- `overrides.md`：对通用组件的明确覆盖；
- `open-questions.md`：尚未确认的问题。

项目特例不得自动提升为 Domain 或 Policy。

## 8. Evidence

Evidence Registry 保存来源的用途、位置、敏感级别和可选哈希。原始材料不必复制进仓库。对于只存在于本机或受控存储中的文件，应设置 `required: false`；文件存在时仍会校验哈希。

## 9. 可生长性

结构的稳定主干是 Space、Policy、Domain、Workflow、Artifact、Project 和 Evidence。系统增长时增加组件和 Profile，而不是不断创造新的顶层分类。
