# Platform Course JSON Output Contract

Emit the confirmed course design as an **importable MindNexus platform course JSON**.
The platform JSON schema authority is `docs/course-json-format.md`; the publish gate
requires every stage spec to carry `stage_key` + an `evaluation_template`
(`dimensions` + `core_comment_prompt`). `stage_specs` / `stage_key` are canonical;
Validate the emit against that gate before handing off.

内容仓同时要求两套可互相校验的产物：可导入平台的 `course.json` + zip，以及可直接推送
Forgejo/GitHub 课程仓库的 `course-repo-v1` 目录树（`course.yaml` / `chapters/` /
`practices/` / `stages/` / `assets/manifest.yaml`）。`course.json` 是单一内容源；
`chapters[].chapter_key`、`practices[].practice_key` 必须是稳定逻辑键（`^[a-z0-9][a-z0-9_-]*$`），
仓库产物里的文件名与键逐一对应。

## 1. Emit Contract

```jsonc
{
  "id": "english_lowercase_slug",       // OPTIONAL for course packages; when absent the platform generates a new course id on import
  "title": "Course title",                  // required
  "description": "Course description",
  "cover_image_url": null,
  "tags": ["AI通识", "Agent"],              // optional multi-value labels (category 列已删除，tags 是唯一分类语义)
  "preparation_note": "开课前请完成…",       // optional ≤500 chars; 课前准备区块说明（工具清单引用平台笔记，导入后在 GUI 配置）
  "sessions": [                             // optional 期次（可选发布信息；不带=纯草稿，导师 GUI 后补）
    {                                       //   带上则发布门禁「≥1 期次」开箱即过（Agent 测试快速通路）
      "title": "第一期",                     // optional; default 第 N 期
      "session_number": 1,                  // optional; default list order 1..N
      "start_date": "2026-11-01T10:00:00Z", // required (期次起止，datetime)
      "end_date": "2026-11-30T18:00:00Z",   // required
      "delivery_mode": "online",            // online=视频会议 / offline=线下
      "meeting_url": "https://…",           // online 时；location 用于 offline
      "max_students": 30,                   // optional
      "session_dates": ["2026-11-05", "2026-11-12"],  // optional 显式上课日期列表（0095 唯一真相源，去重排序，≤400）
      "schedule_start_time": "19:00",       // dates 非空时必填
      "schedule_end_time": "21:00",         // dates 非空时必填且晚于开始
      "schedule_note": "改排期说明（仅成员可见）"   // optional
    }
  ],
  "status": "draft|pending|published",      // default pending（导入恒为 draft）
  "pricing_type": "free|paid",              // default free
  "requires_approval": false,
  "price_cents": 0,                         // paid>0, free forced to 0
  "currency": "CNY",
  "is_referenceable": true,
  "referenceable_cases": "all|selected|none",
  "lessons": [                              // teaching chapters (Markdown; legacy inline form)
    { "title": "...", "content": "...", "order_index": 0 }
  ],
  "chapters": [                             // chapters as package files (preferred for course packages)
    { "title": "...", "chapter_type": "markdown",
      "content_file": "chapters/01-intro.md",   // package-relative md path; alternative to inline markdown_content
      "summary": "...", "order_index": 0 }
  ],
  "assignments": [                          // one core project per course
    {
      "id": "assignment_slug",
      "title": "Project title",
      "description": "Project purpose",
      "input_materials": [],                 // optional list[dict]; do not use raw strings
      "stage_specs": [                       // canonical name
        {
          "stage_key": "goal_define",       // canonical; ^[a-z][a-z0-9_]*$
          "review_skill": "platform/review-stage-template@v1",  // required: 可移植 <namespace>/<slug>@<tag>；tag 不可为 latest/main
          "title": "阶段标题",
          "description": "阶段目标与交付物",
          "rules": ["acceptance rule 1"],   // at least 1; always include: submit AI interaction log/brief + participant analysis/reflection
          "steps": [                        // learner-side execution scaffolding (3-7; optional but recommended)
            { "order_index": 1, "title": "Step title", "description": "What to do",
              "estimated_minutes": 30,      // nullable
              "resources": [                // 0-3 per step
                { "type": "template|example|short_doc|video_link|external",
                  "title": "Resource title", "url": "https://..." },
                { "type": "package_file",   // package-internal file (course package)
                  "title": "In-package template", "file": "resources/templates/x.md" }
              ]
            }
          ],
          "checklist": [                    // ≥1 item; self-check before formal submission
            { "text": "Checklist item", "required": true }
          ],
          "thinking_requirement": {         // REQUIRED: structured decision evidence gate
            "require_on_process_draft": false,
            "require_on_formal_submit": true,   // default recommendation for real projects
            "required_fields": ["problem_statement", "key_basis"]
          },
          "ai_collab_requirement": {        // platform evidence gate; collected as Submission.content.ai_collab
            "require_on_formal_submit": true,
            "min_items": 1,
            "max_items": 2
          },
          "submission_fields": [             // domain deliverables/judgments only; max 3 required fields
            { "key": "artifact", "title": "Project artifact", "type": "markdown", "required": true }
          ],
          "guide_file": "guides/stage-key-1.md",  // optional: 阶段过程指南（包内文件）
          "evaluation_template": {          // REQUIRED by publish gate
            "dimensions": [                 // ← derived from Assessment Bundle dimension
              { "key": "dim_key", "title": "Dimension name", "weight": 60,   // 整数权重；阶段内合计 100
                "levels": [                 // optional; quantified 1-4 for agent pre-scoring
                  {"level": 1, "label": "未达标", "indicator": "checkable indicator"},
                  {"level": 3, "label": "胜任", "indicator": "checkable indicator"}
                ],
                "agent_indicators": ["agent-checkable criterion 1", "agent-checkable criterion 2"]
              },
              { "key": "decision_quality",  // REQUIRED thinking-evidence dimension
                "title": "思考证据质量", "weight": 40,   // 与上面一维合计 100
                "levels": [
                  {"level": 1, "label": "未达标", "indicator": "决策说明缺失或与交付无关（空话/套话）"},
                  {"level": 2, "label": "发展中", "indicator": "有决策说明但与交付弱绑定，未提放弃方向"},
                  {"level": 3, "label": "胜任", "indicator": "核心问题与决策依据清晰，与交付强绑定，有真实放弃记录"},
                  {"level": 4, "label": "优秀", "indicator": "取舍有依据、风险自知，放弃方向具体且反思有洞察"}
                ],
                "agent_indicators": [
                  "problem_statement 是否具体且与本次交付绑定",
                  "key_basis 是否引用真实依据（反馈/约束/原则/案例）而非口号",
                  "alternatives 是否具体并说明放弃原因（防表演性填空）"
                ]
              }
            ],
            "core_comment_prompt": "评价最强能力与主要缺口；若配置了 thinking_requirement，必须同时评价思考证据（决策真实性、与交付的一致性、放弃方向的具体性），不得只看最终效果"
          }
        }
      ],
      "submission_requirements": [          // required deliverables; every stage also requires AI log + reflection
        { "title": "deliverable", "required": true },
        { "title": "AI interaction log/brief", "required": true },
        { "title": "Participant analysis/reflection", "required": true }
      ],
      "rubric": [                           // weights MUST sum to 1.0
        { "criterion": "dim1", "description": "...", "weight": 0.25 }
      ],
      "is_referenceable": true
    }
  ],
  "practices": [                            // course practices = classroom exercises (项目才是毕业设计)
    {
      "practice_key": "ex-1",               // stable key; matches practices/ex-1.yaml in course-repo-v1
      "title": "Practice title",
      "instruction": "What to do, how to redo it freely (≤5000 chars)",
      "kind": "experience|training|evidence",     // warm-up / drill / artifact rehearsal
      "submission_mode": "none|reflection|text|link|attachment",
      "chapter_title": "Must exactly match one chapters[].title (anchor)",
      "required": false,                          // practices are for learning; default optional
      "contributes_to_stage_key": null,       // definition-level hint only, no data binding
      "expected_artifact": "Short description of the practice output",
      "ai_feedback_template": { "focus": "What the AI feedback should check" }
    }
  ]
}
```

#### Submission field and AI evidence contract

`submission_fields` is reserved for domain deliverables and judgments, never platform AI/reflection metadata.
Allowed field types are `text`, `textarea`, `markdown`, `list`, `group_list`, `asset`, `link`, `single_select`, and `confirm`.
At most `MAX_REQUIRED_SUBMISSION_FIELDS = 3` fields may have `required: true`; make non-core domain fields optional rather than adding form burden. AI collaboration evidence is a separate platform layer: configure `ai_collab_requirement` (`require_on_formal_submit` boolean, optional `min_items` 1–2 and `max_items` from `min_items`–5), which the platform stores in `Submission.content.ai_collab`. Do not create an `ai_collab` item inside `submission_fields`. Structured thinking evidence remains separately configured through `thinking_requirement` and stored in `content.thinking`.

`assignments[].input_materials`, when present, is a list of objects (`list[dict]`), not raw strings. `submission_requirements`, when present, is likewise an array of objects.

## 1.1 Guided interaction layer（必须覆盖每个练习与阶段）

`practices[].interaction` 与 `assignments[].stage_specs[].interaction` **都必须存在并启用**（2026-12-27 内容质量要求）：
`schema_version=1`、`enabled=true`、`default_mode="guided"`、`steps` ≥3、至少一个带**内联
`prompt.text`** 的 `ai_guided: true` 步骤、`fallback.text` 非空；不得使用旧术语「里程碑 / milestone」。
It never changes `submission_mode`; final artifacts still use the existing mode / `submission_fields`.

- **练习**：必须含 `judgment_trace` 步骤（`ai_guided: true` + 内联 prompt.text，引导记录问题/依据/放弃方向）；
  `interaction.submission.mode` 必须等于练习的 `submission_mode`；练习不支持 `maps_to`。
- **阶段**：必须含 `judgment_evidence` 步骤（`ai_guided: true` + 内联 prompt.text），引导收集
  `content.thinking`（`problem_statement` / `key_basis` / `alternatives`）与 `content.ai_collab`
  （`intent` / `options` / `choice` / `prediction` / `verify`）；步骤应来自本阶段标题、说明、验收规则与
  交付字段，不能是通用占位文案。`thinking_requirement`（formal=true，required_fields 含
  `problem_statement` + `key_basis`）与 `ai_collab_requirement`（formal=true）必须开启。
- **评分维度**：`evaluation_template.dimensions` 必须含 `decision_quality`（思考证据质量，1–4 级 +
  `agent_indicators`）；阶段 `rules` 与 `checklist` 必须要求提交结构化思考证据，`core_comment_prompt`
  必须评价思考证据层。

```jsonc
"prompts": [                              // optional registry; ref-target for interaction steps
  { "key": "material_diagnosis", "version": 1, "text": "可直接复制的提示词…" }
],
"practices": [
  {
    // … existing practice fields …
    "interaction": {
      "schema_version": 1,
      "enabled": true,
      "default_mode": "guided",           // guided | full
      "steps": [
        {
          "key": "s1",                     // stable id; changing it breaks existing traces
          "question": "先选一个方向",
          "options": [{ "id": "a", "label": "生活方式" }, { "id": "b", "label": "空间叙事" }],
          "allow_other": true,
          "ai_guided": false,
          "prompt": { "text": "可直接复制的提示词…" }   // 推荐内联；ref 仅作兼容
        }
      ],
      "fallback": { "text": "AI 引导暂不可用时的静态说明" },
      "reflection": {
        "enabled": true,
        "fields": [
          { "key": "reflection_result", "type": "single_select", "title": "结果如何？",
            "required": true,
            "options": [{ "value": "good", "label": "好" }, { "value": "bad", "label": "不好" }] }
        ]
      },
      "submission": { "mode": "text", "fields": [] }   // mode ∈ existing five values
    }
  }
]
```

Validation: `schema_version=1`; `enabled` boolean; step `key` unique; option `id` unique; `ai_guided`
boolean; each `prompt` has non-empty `text` or a `prompt:<key>@<version>` ref resolvable in `prompts[]`;
`reflection.fields[].type` ∈ `single_select|confirm|textarea` (single_select needs non-empty options);
`submission.mode` ∈ five values; `fields[].generation` ∈ `text|image|audio|video`.

Design gates (deterministic auditor enforces): `enabled: true` requires `fallback.text`;
every step carries a non-empty `question` and is executable (options, `allow_other`, or `ai_guided`);
每个练习/阶段必须有 ≥3 步且至少一个 `ai_guided` 带内联 prompt.text；阶段必须有 `judgment_evidence`，
练习必须有 `judgment_trace`。
`steps[].maps_to` (optional, **stage interaction only**) names a `key` in the same stage's
`submission_fields`; the runner pre-fills blank fields from the step answers (choice label or "other"
text; multiple steps mapping to one field join with newline). Practices do not support `maps_to` in
v1 — the practice trace stays an experience record, cited into stage submissions via the manual
`practice_refs` channel.

## 2. Mapping From Design Contracts

| Skill contract (design) | Platform course JSON |
|---|---|
| `Project.project_title/purpose` | `assignments[].title/description` |
| `Project.stages[].stage_key/title/purpose/artifact` | `stage_specs[].stage_key/title/description` (+ `rules` from `artifact.quality`/`evidence_gate`) |
| `Project.stages[].mandatory_submissions` (`ai_interaction_log_brief`, `participant_analysis_reflection`) | `stage_specs[].rules` + `assignments[].submission_requirements[]` (always `required: true`) |
| `Project.stages[].steps` | `stage_specs[].steps` (learner-side execution scaffolding; 3–7 steps, 0–3 resources each) |
| `Project.stages[].checklist` | `stage_specs[].checklist` (≥1 self-check item before formal submission) |
| `Project.stages[].thinking_requirement` | `stage_specs[].thinking_requirement` (required structured decision-evidence gate) |
| `Assessment Bundle.capability_matrix.dimensions[].dimension_key/name` | `evaluation_template.dimensions[]` + `rubric[].criterion` |
| `Assessment Bundle.stage_templates[].core_comment_prompt` | `evaluation_template.core_comment_prompt` |
| `final_deliverable` / `success_evidence` | `submission_requirements[]` |
| training modules / classroom exercises / spaced-review drills | `practices[]` (never stages; never part of the evaluation chain) |
| learning nodes / source coverage | `lessons[]` chapters |
| knowledge / engineering-method / tool-usage content | `lessons[]` chapters (group by kind) |

`steps`/`checklist`/`resources` are **learner-side scaffolding**: they tell the participant *how* to work
through a stage and what to self-check before submitting. They never replace `rules` (acceptance
criteria) or `submission_requirements` (AI interaction log/brief + participant analysis/reflection are
always `required: true`). The evaluation and submission authority is unchanged.

`thinking_requirement` is the **decision-evidence gate**: when `require_on_process_draft` /
`require_on_formal_submit` is true, the matching submission must carry a structured
`thinking` object (`problem_statement`, `key_basis`, optional `alternatives[]` of
`{title, why_not}`). It complements — never replaces — the narrative reflection
(AI log/brief + analysis) already mandatory via `submission_requirements`:
thinking is the short decision layer ("why this, what was dropped"), reflection is the
narrative layer ("what was done, what AI contributed").

Group `lessons[]` by three kinds: **knowledge** (concepts), **engineering method** (how-to), and
**tool usage** (how to use each tool). A complete course has project stages (the PBL path)
plus teaching chapters of these kinds; if a kind is absent, state why.

`evaluation_template.dimensions[].weight` is a required **integer** weight and must sum to
**100** within its stage (2026-12-27 统一口径；0–1 浮点已废弃，课程仓库编译器会拒绝浮点)。
权重只表达维度重要性，**不得**据此输出总分、平均分或自动徽章结论；课程与阶段评价仍按
1–4 级锚点、证据引用和核心评语给出。旧的 `rubric` 条目只是派生兼容视图，不另设一套量纲。

#### 评价技能模板仓库（`review_skill`）

阶段评价技能放在独立 skill repo（一技能一仓：`SKILL.md` + `references/**`、`scripts/**`、`samples/**`），
课程只写可移植引用 `review_skill: <namespace>/<slug>@<tag>`；编译器把 tag 解析为 commit SHA 并快照技能正文。
内容仓的公共模板为 `platform/review-stage-template@v1`（源目录 `skill-repos/platform/review-stage-template/`，
可直接推 Forgejo/GitHub）。tag 必须是显式版本（禁止 `latest` / `main` / `HEAD`）；解析不到时编译 fail-closed，
不回退旧版本。推送到真实课程仓库前，平台需登记对应 `AiSkill` 的 namespace/slug/forgejo_repo_id。

## 3. Validation Gate (before hand-off)

**Deterministic auditor (mandatory):** run `goal-oriented-pbl-course/scripts/audit_package.py <pkg-dir>` — it encodes every check below plus rule 3/15/16 hard gates (submission_requirements AI-log/reflection items, checklist AI/reflection items, `guide_file` existence, steps 3-7 with real descriptions, practice enums/anchors). Exit code 0 = hand-off allowed; any ERROR blocks hand-off.

- `id`/`title` present; `lessons` and `assignments` arrays valid.
- Exactly one core `assignment` (one project per course).
- `rubric` weights sum to `1.0` (platform rejects otherwise with `422`); stage `evaluation_template.dimensions[].weight` are integers summing to `100`.
- Every `stage_spec` has a unique `stage_key` AND an `evaluation_template` with
  non-empty `dimensions` + `core_comment_prompt` (publish gate `_validate_framework`).
- Every stage enables `thinking_requirement` (formal=true, required_fields含 `problem_statement` + `key_basis`) and `ai_collab_requirement` (formal=true); `evaluation_template.dimensions` 必须含 `decision_quality`（1–4 级 + `agent_indicators`），`core_comment_prompt` / `rules` / `checklist` 必须要求并评价思考证据。
- Every practice and every stage has a guided `interaction`（enabled=true、default_mode=guided、≥3 步、至少一个带内联 `prompt.text` 的 `ai_guided` 步骤、`fallback.text`）；练习含 `judgment_trace` 且 `interaction.submission.mode == submission_mode`；阶段含 `judgment_evidence`；交互内不得出现旧术语「里程碑 / milestone」，内容/指南/章节统称「阶段（stage）」。
- Every stage spec carries `review_skill` (`<namespace>/<slug>@<tag>`, explicit immutable tag; default template `platform/review-stage-template@v1`).
- Every chapter/practice carries a stable `chapter_key` / `practice_key` (`^[a-z0-9][a-z0-9_-]*$`, unique in course); these become repo filenames.
- `submission_fields` contains only domain fields of the nine allowed types and has at most three `required: true` fields; AI collaboration uses `ai_collab_requirement` and is stored in `Submission.content.ai_collab`.
- Every stage's `submission_requirements` includes the **AI interaction log/brief** and the
  participant's **analysis/reflection** as `required: true` deliverables.
- ≥2 stages, ≥3 rubric criteria.
- When `steps` is present: 3–7 entries with ascending `order_index`; when `checklist` is present:
  ≥1 entry. These fields are optional scaffolding — an absent `steps`/`checklist` must not break
  import or the publish gate (the platform treats them as opaque JSON in `deliverable_spec`).
- `thinking_requirement` is required for every stage (opaque to import/publish); `required_fields` entries must be
  a subset of `problem_statement | key_basis` (MVP) and must include both.
- When `practices` is present: every `kind` ∈ `experience|training|evidence`, every
  `submission_mode` ∈ `none|reflection|text|link|attachment`, every `chapter_title` exactly matches
  one `chapters[].title` (unresolved anchors import as unlinked practices — a quality failure),
  `contributes_to_stage_key` (when set) matches a real `stage_key`, and no practice carries
  an `id` (packages with platform ids are rejected with 422).
- **Author-grade content (rule 16):** semantic stage keys (no `m_xxxx` hex slugs); every step has
  a concrete `description` + `estimated_minutes`; dimension `key`s match `^[a-z][a-z0-9_]*$` (titles may
  stay in the course language); `agent_indicators` are concrete checkable questions, never
  "`<title>`是否达成" templates; chapters carry `summary` + `duration_minutes`; in a course package,
  chapter bodies are `chapters/*.md` via `content_file` (inline `markdown_content` is a legacy fallback,
  not package style).

## 4. Golden Reference

`content/course_opening_guide.json` is a passing, importable example (imports via
`POST /api/v1/courses/import`). Use it as the shape reference when emitting a new course.
`../mindastra-content/course-packages/westlake-ip-card-design/` is a passing **course package** example
(directory + zip, imports via `POST /api/v1/courses/import-package`); its repo-compatible mirror
`../mindastra-content/course-repos/westlake-ip-card-design/` is the `course-repo-v1` reference.

## 5. Course Package Layout (directory + zip)

When source material includes files (chapter notes, examples, templates, images, css/js,
detailed process guides), emit a **course package** instead of a single inline JSON —
structure identical to `course.json` above plus package files:

```
<course-package>/                     # zip root or course-packages/<slug>/ (content repo)
├── course.json                       # manifest (this contract; chapters use content_file)
├── chapters/*.md                     # chapter notes referenced by chapters[].content_file
├── guides/*.md                       # 阶段过程指南，由 stage_specs[].guide_file 引用
└── resources/**                      # images / examples / templates referenced by resources[].file (package_file)
```

同一份内容源在内容仓还产出可直接推送的课程仓库树：

```
course-repos/<slug>/
├── course.yaml                       # v1 编排 + 课程元信息/项目
├── chapters/<chapter_key>.md         # frontmatter 含 chapter_key（与文件名一致）
├── practices/<practice_key>.yaml
├── stages/<stage_key>.yaml           # 含 evaluation_template + review_skill
├── guides/** resources/** courseware/**   # 与课程包同路径的附件
└── assets/manifest.yaml              # 媒体清单（tag 构建自动转存 COS）
```

校验命令（内容仓）：`python3 scripts/build_course_artifacts.py check --backend ../mindnexus/backend`
（在 `mindastra-content` 根目录执行；`build` 从同一源重建 zip 与 `course-repos/`，`check` 逐文件逐字段校验并调用平台编译器）。

Rules:
- A course package is an **offline content asset**: it carries format + content only. Import **creates a new course draft** — pure insert, no update/overwrite/delete. Platform ids (`id`, assignment ids, practice ids) are generated by the import backend; **a package carrying any platform id is rejected with a clear message** (MVP has no revision/update semantics).
- `content_file` / `guide_file` / `resources[].file` are package-relative paths; the file MUST exist in the package (missing → import 422).
- Markdown relative references inside `chapters/*.md` / `guides/*.md` (images, media, files) are auto-collected as package assets and rewritten to `/api/v1/assets/{id}/raw`. Resolution is **markdown-standard**: relative to the referencing file's directory first (`./images/x.png` from `chapters/01.md` → `chapters/images/x.png`), with package-root-relative paths as fallback; `./x` and `x` deduplicate to one asset. Unresolvable refs stay as-is (external links allowed).
- **Media writing contract**: `![alt](path)` renders as `<img>` — images only. Audio/video MUST be written as HTML tags (`<video controls src="media/clip.mp4"></video>`, `<audio controls src="media/narr.mp3"></audio>`); they are collected, uploaded, and sanitized the same way (allowed: `.mp4` `.mp3`).
- `thinking_requirement` / `ai_collab_requirement` / `steps` / `checklist` ride along inside `stage_specs` exactly as in single JSON; the import pipeline treats them as opaque JSON (no package files needed).
- Optional publish info rides in the manifest root: `tags` / `preparation_note` / `sessions[]` (see §1). All are optional — a bare manifest imports as a pure draft with zero publish info. `sessions[]` is validated on import (dates without schedule times → 422 Chinese error). The preparation **tool checklist** references platform note documents and can therefore NOT live in a package — configure it post-import via GUI (`课程管理 → 课前准备`) or `PUT /api/v1/courses/{id}/preparations`.
- Publication gates (all verified server-side at publish): ≥1 期次, capacity > 0, mentor accepted + owner/navigator dual confirm, evaluation framework complete (1 core project, ≥2 stages with evaluation templates). A package carrying `sessions[]` clears the 期次 gate on import.
- Zip: one `course.json` at package root (a nested folder containing it is auto-detected); absolute paths and `..` escapes are rejected.
- Platform entry points: single JSON → `POST /api/v1/courses/import`; package zip → `POST /api/v1/courses/import-package`. Full design: `docs/COURSE_PACKAGE_IMPORT_DESIGN.md`.
- Course repo push: `course-repos/<slug>/` → Forgejo/GitHub 课程仓库 `main`；平台 webhook 编译 draft，打 tag 才物化到学员可见内容。

## 6. Agent Import Guide（AI Agent 调用契约）

两个导入端点都已接入 API Key 通道（`require_scopes`），Agent 可免 JWT 全流程建课：

| 通道 | 端点 | scope | 载荷 |
|---|---|---|---|
| 单 JSON | `POST /api/v1/courses/import` | `course:import` | JSON body（§1 形状） |
| 课程包 zip | `POST /api/v1/courses/import-package` | `course:import` | multipart `file=<zip>`（≤200MB） |

- 鉴权：`Authorization: Bearer mnk_...`（API Key）。key 只能调用 scope 白名单内端点；`course:import` 覆盖两导入端点 + 课程导出（key 属主同时须为课组成员）。
- 成功：`201 {"course": {"id": "course_…", …}, "message": "课程已导入为草稿…"}`。**拿 `course.id` 做后续一切操作**（期次/课件/发布）。
- 失败：`422 {"detail": "<中文提示>"}`（zip 损坏/引用缺失/平台 id/期次校验失败）；`403`（key 越权/带平台课程 id）。
- Agent 建课最小闭环（按序）：
  1. 导入课程包（manifest 建议携带 `sessions[]` + `capacity`）→ 201 取 `course.id`；
  2. 导入/上传课件 zip → `POST /api/v1/courses/{id}/courseware`（scope `courseware:write`；上传即草稿）→ `POST …/courseware/publish`（仅 FACILITATOR）；
  3. 课前准备工具清单（可选）：`PUT /api/v1/courses/{id}/preparations` `{"note": "…", "items": [{"document_id": "doc_…", "order_index": 0}]}`；
  4. 发布流程需 creator/导师双确认（GUI 或对应 command 端点），Agent 导入后以草稿态交付人工确认发布。
- 课件制作规范另见已归档技能 [`../achive/interactive-courseware/SKILL.md`](../achive/interactive-courseware/SKILL.md)。
