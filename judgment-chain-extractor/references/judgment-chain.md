# 判断链（Judgment Chain）

> 目标：产出**能直接提交到平台**的结构化证据。字段与限长逐字对齐平台校验，多一个键就会被拒。

## 1. 提交载荷

```jsonc
{
  "deliverable_content": "正文（Markdown）：我做了什么、现在在哪、还剩什么没解决",
  "thinking": {
    "problem_statement": "我要解决的问题是什么",
    "key_basis": "我凭什么这么判断（依据）",
    "alternatives": [
      { "title": "我考虑过的另一条路", "why_not": "为什么没走它" }
    ]
  },
  "ai_collab": [
    {
      "intent": "我向 AI 要什么、为什么",
      "options": "AI 给出几个方案／几条路，各自要点",
      "choice": "我选了哪个、为什么、放弃了哪个",
      "prediction": "我预期它会在哪对、在哪会错",
      "verify": "我怎么验的（问真人／查数据／实测／找反例）+ 结果"
    }
  ],
  "fields": {}
}
```

## 2. 平台硬约束（会 422 的）

### `thinking`（`backend/app/schemas/work_process_note.py`）

| 字段 | 约束 |
| --- | --- |
| `problem_statement` | 字符串，≤ **500** 字 |
| `key_basis` | 字符串，≤ **500** 字 |
| `alternatives` | 数组，**最多 3 条**；每条 `title` 1–**200** 字、`why_not` ≤ **500** 字 |
| 其他键 | **禁止**（`extra="forbid"`，未知字段直接报错） |

阶段要求 `required_fields` 只能取 `problem_statement` / `key_basis` 的子集。

### `ai_collab`（`backend/app/schemas/ai_collab.py`）

| 字段 | 约束 |
| --- | --- |
| 条目数 | 阶段配置 `min_items` 1–2、`max_items` 1–5（默认 1–2） |
| `intent` | **必填**，1–**1000** 字 |
| `options` | **必填**，1–**2000** 字 |
| `choice` | **必填**，1–**2000** 字 |
| `prediction` | 可选，≤ **1000** 字 |
| `verify` | 可选，≤ **1000** 字 |
| 其他键 | **禁止**（`extra="forbid"`） |

### `fields`（领域字段）

- 类型只有 9 种：`text / textarea / markdown / list / group_list / asset / link / single_select / confirm`——**没有 `number`**，数字用 `text`。
- `group_list` 子字段只能是 `text` / `textarea`。
- key 必须 `^[a-z][a-z0-9_]*$`。
- **最多 3 个 required**。AI 协作裁决走 `ai_collab`，不占这个名额。

## 3. 出处走 sidecar（关键）

平台对 `thinking` 与 `ai_collab` 都是 `extra="forbid"`，所以**出处不能放进提交载荷**。写进 `provenance.json`：

```jsonc
{
  "thinking.problem_statement": ["r3"],
  "thinking.key_basis": ["r5", "r7"],
  "thinking.alternatives[0].why_not": ["r9"],
  "ai_collab[0].intent": ["r1"],
  "ai_collab[0].choice": ["r6", "r8"],
  "ai_collab[0].verify": ["r12"]
}
```

规则：**每个必填字段都必须在 provenance 里有轮次引用**；引用的轮次必须在账本里存在；值写不出来时登记到 `gaps`。

## 4. `gaps`（不许把空写成编的）

```jsonc
{
  "gaps": [
    { "field": "ai_collab[0].verify", "reason": "未找到：这次没有做外部验证" }
  ]
}
```

**空着比编着强。** 有一个 gap，说明这一步你其实没做——这本身就是证据。

## 5. 语义红线

1. **E 的 `prediction` ≠ C 的 `prediction`**：E 记「预判 AI 会在哪里错」，C 记「预判现实会发生什么」。两处都填，**不许合并**。
2. **`verify` 三档外部锚**：弱锚（问了一个真人／查了一份公开资料）／单锚（一次实测／一次询价／一条可核对记录）／交叉锚（两个独立来源互证，或预测被现实验证或推翻）。写"又问了一遍 AI"等于没验。
3. **`choice` 必须有自己的理由与放弃项**。只写"我觉得 B 更好"不算。
4. **`intent` 写"我让 AI 帮我做设计"视为未填**。
