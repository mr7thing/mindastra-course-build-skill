# 发到平台（Agent 提交通路）

> 唯一真源：Mindastra 仓 `.trellis/spec/backend/mcp-agent-submission-contracts.md` 与 `submission-fields-contracts.md`。本文只讲提炼产物怎么落地，冲突时以彼为准。

## 1. 规格先行三步律

**读规格 → 按规格产出 → 提交。** 禁止猜格式。

- 阶段规格唯一真相源 = `WorkStage.deliverable_spec`（版本 `StageDefinition` 的投影；`course_assignments.stage_specs` 列已退役）。
- 提交门禁 = `thinking_requirement`（思考证据）+ `ai_collab_requirement`（AI 协作裁决）+ `submission_fields`（结构化字段）。三者互相独立。
- **探讨形态**（无 SOP）下阶段由作者自建，`deliverable_spec` 可能为空——那就按容器级默认要求产出判断链，不要因为"没有规格"就不写证据。

## 2. 通道

| 动作 | 端点 | scope | 备注 |
| --- | --- | --- | --- |
| 阶段正式提交 | `POST /works/{pid}/stages/{mid}/submissions` | `learn:submit` | 仅项目 owner；**Submission 不可变** |
| 练习提交 | `PUT /course-practices/{pid}/my-submission` | `learn:submit` | PUT upsert，幂等覆盖 |
| 读阶段规格 / 提交历史 | `GET /works/{pid}`、`GET .../submissions` | `read:content` | 先读再写 |

## 3. 提交前必须知道的四件事

1. **不可变**：每次 POST 都是一条新记录，`(project_id, milestone_id, sequence_number)` 唯一。
2. **先查后提交**：网络超时重试前先列提交历史（自查 author_id / 时间），**禁止裸重试**造成重复正式提交。
3. **额度有限**：单 (项目, 阶段) 已凝固提交版本数 ≤ `courses.submission_version_cap`（默认 3，1–10）。超限会被 400 拒绝。
4. **草稿不占额度**：还没想清楚时写 `WorkStage.deliverable_content`（不产生 Submission、不占额度、不触发评价链）。

## 4. 幂等与回执

- 带 `client_submission_id`（≤64）做幂等键：同键重放返回首次提交。
- `gate_report` **只能由服务端生成**，客户端带这个字段直接 422。
- 提交成功后可能带 `gate_warnings`（level: none/attention/strong）：**不阻断**，是可操作提示，前端据此决定是否渲染。

## 5. 资产

- 链接即资产：正文里的 `/api/v1/assets/{id}/raw` 是平台全域对象（sha256 去重），引用跨导入不失效。
- 新增二进制（图片、模型、渲染图）先 `asset:upload` 再在正文里引用。

## 6. 通道选择

- 想留痕、要版本、要被回应 → 正式提交（不可变 + 额度）。
- 还在改、随时覆盖 → 草稿（`deliverable_content`）。
- 只是过程记录、还没形成判断 → 过程稿（`process-notes`，注意：服务端能力已实现、前端入口为零）。
