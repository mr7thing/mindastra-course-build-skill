#!/usr/bin/env python3
# =============================================================================
#  MindNexus 课程包审计器（goal-oriented-pbl-course 技能的确定性执行臂）
# -----------------------------------------------------------------------------
#  职责：把一个课程包目录（course.json + chapters/ + guides/ + resources/）
#        按三层规则打分，输出可复现的违规清单。
#
#  规则三源（冲突时以源码为准）：
#    1. 平台硬门禁  backend/app/services/course_repo_export.py / course_compiler.py
#                   （course-repo-v1 编译：阶段 evaluation_template 维度 weight 为整数）
#                   backend/app/services/course_publication_service/gates.py（阶段规格）
#    2. 契约文档    .trellis/spec/backend/course-package-import-contracts.md
#                   .trellis/spec/backend/pbl-process-scaffolding-contracts.md
#    3. 作者级要求  SKILL.md 规则 3/13/14/15/16 + references/platform-course-json.md §3
#
#  分级：ERROR = 导入/发布失败或规则 16 判定为"模板级填充"，必须修；
#        WARN  = 内容深度不足，人工判断。
#
#  用法：python3 audit_package.py <pkg-dir> [<pkg-dir> ...]
#        python3 audit_package.py --all   # 扫 ../mindastra-content/course-packages/*
#  退出码：0 全部通过；1 存在 ERROR；2 用法/IO 错误。
# =============================================================================

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
#  常量：契约里的枚举与正则
# ---------------------------------------------------------------------------
SLUG = re.compile(r"^[a-z][a-z0-9_]*$")
STABLE_KEY_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")  # course-repo-v1 逻辑键字符集
PRACTICE_KINDS = {"experience", "training", "evidence"}
SUBMISSION_MODES = {"none", "reflection", "text", "link", "attachment"}
RESOURCE_TYPES = {"template", "example", "short_doc", "video_link", "external", "package_file"}
SUBMISSION_FIELD_TYPES = {"text", "textarea", "markdown", "list", "group_list", "asset", "link", "single_select", "confirm"}
MAX_REQUIRED_SUBMISSION_FIELDS = 3
AI_META_FIELD_KEYS = {
    "ai_collab", "ai_interaction_record", "ai_interaction_brief", "ai_interaction_log",
    "ai_tool_log", "ai_advice_picked", "self_reflection", "my_stance",
    "direction_iteration", "ai_reflection",
}
THINKING_FIELDS = {"problem_statement", "key_basis"}
EPS = 0.011  # 浮点权重容差（0.25*4 / 0.3+0.4+0.3 均需落在 1.0±EPS）
MIN_CHAPTER_CHARS = 600  # 作者级章节正文下限（WARN）
DIMENSION_WEIGHT_TOTAL = 100  # 2026-12-27：阶段评价维度权重统一为整数且合计 100
REVIEW_SKILL_RE = re.compile(
    r"^(?P<namespace>[a-z0-9][a-z0-9_-]{0,63})/"
    r"(?P<slug>[a-z0-9][a-z0-9_-]{0,63})"
    r"@(?P<tag>[A-Za-z0-9][A-Za-z0-9._-]{0,63})$"
)
MOVING_TAGS = {"latest", "main", "master", "HEAD"}


def _stage_key(spec: dict) -> str | None:
    """当前课程包用 stage_key；接受旧 milestone_key 作为过渡。"""
    return spec.get("stage_key") or spec.get("milestone_key")


class Report:
    """违规收集器：ERROR/WARN 分桶，按包聚合。"""

    def __init__(self, name: str) -> None:
        self.name = name
        self.errors: list[str] = []
        self.warns: list[str] = []

    def err(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warns.append(msg)

    def dump(self) -> None:
        print(f"\n=== {self.name} ===")
        for m in self.errors:
            print(f"  ERROR  {m}")
        for m in self.warns:
            print(f"  WARN   {m}")
        if not self.errors and not self.warns:
            print("  OK")
        print(f"  -> {len(self.errors)} error(s), {len(self.warns)} warning(s)")


def _load(pkg: Path) -> tuple[dict, Report] | None:
    """读取 manifest；失败直接返回终局报告。"""
    rep = Report(pkg.name)
    mf = pkg / "course.json"
    if not mf.is_file():
        rep.err("缺少 course.json（manifest）")
        rep.dump()
        return None
    try:
        data = json.loads(mf.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        rep.err(f"course.json 不是有效 JSON: {e}")
        rep.dump()
        return None
    return data, rep


# ---------------------------------------------------------------------------
#  1. 平台绑定数据：课程包是离线内容资产，任何 id 都是污染
# ---------------------------------------------------------------------------
def audit_ids(m: dict, rep: Report) -> None:
    if m.get("id"):
        rep.err("manifest 含平台 id（导入会生成全新课程草稿，须移除 `id`）")
    for i, a in enumerate(m.get("assignments") or []):
        if a.get("id"):
            rep.err(f"assignments[{i}] 含平台 id（须移除）")
    for i, p in enumerate(m.get("practices") or []):
        if p.get("id"):
            rep.err(f"practices[{i}] 含平台 id（须移除）")


# ---------------------------------------------------------------------------
#  2. 章节：包内必须文件化（规则 14/16），且携带 summary + duration_minutes
# ---------------------------------------------------------------------------
def audit_chapters(m: dict, pkg: Path, rep: Report) -> list[str]:
    chapters = m.get("chapters") or []
    if not chapters:
        lessons = m.get("lessons") or []
        rep.err(f"无 chapters（仅 lessons={len(lessons)}）；课程包必须用 chapters[].content_file")
        return []
    titles: list[str] = []
    for i, c in enumerate(chapters):
        tag = f"chapters[{i}] {c.get('title') or '<无标题>'}"
        if not c.get("title"):
            rep.err(f"chapters[{i}] 缺少 title")
        titles.append(c.get("title") or "")
        cf = c.get("content_file")
        if c.get("markdown_content"):
            rep.err(f"{tag}: 内联 markdown_content（包内章节必须外化为 chapters/*.md）")
        if not cf:
            rep.err(f"{tag}: 缺少 content_file")
        else:
            f = pkg / cf
            if not f.is_file():
                rep.err(f"{tag}: content_file 不存在 -> {cf}")
            else:
                body = f.read_text(encoding="utf-8")
                if len(body.strip()) < MIN_CHAPTER_CHARS:
                    rep.warn(f"{tag}: 正文仅 {len(body.strip())} 字符（<{MIN_CHAPTER_CHARS}，疑似占位）")
        if not c.get("summary"):
            rep.err(f"{tag}: 缺少 summary（规则 16）")
        dm = c.get("duration_minutes")
        if not isinstance(dm, int) or dm <= 0:
            rep.err(f"{tag}: duration_minutes 必须为正整数（当前 {dm!r}）")
        if not isinstance(c.get("order_index"), int):
            rep.err(f"{tag}: order_index 必须为整数")
    dup = {t for t in titles if t and titles.count(t) > 1}
    if dup:
        rep.err(f"章节标题重复（练习锚点会歧义）: {sorted(dup)}")
    oi = [c.get("order_index") for c in chapters]
    if oi != sorted(oi):
        rep.err(f"chapters order_index 非升序: {oi}")
    chapter_keys = []
    for i, c in enumerate(chapters):
        key = c.get("chapter_key")
        if not isinstance(key, str) or not key:
            rep.err(f"chapters[{i}]: 缺少 chapter_key（course-repo-v1 文件名即逻辑键）")
            continue
        if not STABLE_KEY_RE.fullmatch(key):
            rep.err(f"chapters[{i}]: chapter_key 非法：{key!r}（须匹配 ^[a-z0-9][a-z0-9_-]*$）")
        chapter_keys.append(key)
    dup_ck = {k for k in chapter_keys if chapter_keys.count(k) > 1}
    if dup_ck:
        rep.err(f"chapter_key 重复：{sorted(dup_ck)}")
    return [t for t in titles if t]


# ---------------------------------------------------------------------------
#  3. 评价维度：语义 key + 完整 levels + 具体 agent_indicators（规则 13/16）
# ---------------------------------------------------------------------------
def audit_dimensions(spec: dict, idx: int, rep: Report) -> None:
    tpl = spec.get("evaluation_template") or {}
    dims = tpl.get("dimensions") or []
    tag = f"stage[{idx}] {spec.get('stage_key') or spec.get('milestone_key') or '?'}"
    if not dims:
        rep.err(f"{tag}: evaluation_template.dimensions 为空（发布门禁 422）")
        return
    if not tpl.get("core_comment_prompt"):
        rep.err(f"{tag}: 缺少 core_comment_prompt（发布门禁 422）")
    wsum = 0
    invalid_weights = []
    for d in dims:
        weight = d.get("weight") if isinstance(d, dict) else None
        if isinstance(weight, bool) or not isinstance(weight, int):
            invalid_weights.append((d.get("key") if isinstance(d, dict) else "?", weight))
        else:
            wsum += weight
    if invalid_weights:
        rep.err(f"{tag}: dimensions weight 须为整数（当前 {invalid_weights[:3]}）")
    if wsum != DIMENSION_WEIGHT_TOTAL:
        rep.err(f"{tag}: dimensions weight 和={wsum}，须为 {DIMENSION_WEIGHT_TOTAL}")
    keys = [d.get("key") for d in dims]
    for d in dims:
        k = d.get("key")
        dtag = f"{tag} dim[{k}]"
        if not k or not d.get("title"):
            rep.err(f"{tag}: 维度缺少 key/title")
            continue
        if not SLUG.match(k):
            rep.err(f"{dtag}: key 不符合 ^[a-z][a-z0-9_]*$（须为语义英文 slug）")
        if keys.count(k) > 1:
            rep.err(f"{dtag}: key 重复")
        lv = d.get("levels")
        if lv is not None:
            nums = sorted(x.get("level") for x in lv if isinstance(x, dict))
            if nums != [1, 2, 3, 4]:
                rep.err(f"{dtag}: levels 必须恰为 1-4 完整集（当前 {nums}）")
            for x in lv or []:
                if not isinstance(x, dict) or not x.get("label") or not x.get("indicator"):
                    rep.err(f"{dtag}: levels 每项需含 label/indicator")
                    break
        ai = d.get("agent_indicators")
        if not isinstance(ai, list) or not ai or not all(isinstance(x, str) and x.strip() for x in ai):
            rep.err(f"{dtag}: agent_indicators 需为非空字符串数组")
            continue
        for s in ai:
            if s.endswith("是否达成") or s.startswith(("未满足：", "部分满足：", "完整满足：", "超出预期：")):
                rep.err(f"{dtag}: agent_indicator 是模板残渣 -> 「{s}」（须为可检查的具体问题）")
    # 思考证据契约：配了 thinking_requirement 就必须能评"想没想"
    tr = spec.get("thinking_requirement") or {}
    if tr.get("require_on_formal_submit") or tr.get("require_on_process_draft"):
        if "decision_quality" not in keys:
            rep.err(f"{tag}: 配置了 thinking_requirement 却缺 decision_quality 维度")
        prompt = tpl.get("core_comment_prompt") or ""
        if "思考" not in prompt:
            rep.err(f"{tag}: core_comment_prompt 未要求评价思考层")
        bad = set(tr.get("required_fields") or []) - THINKING_FIELDS
        if bad:
            rep.err(f"{tag}: thinking_requirement.required_fields 越界 {sorted(bad)}")


# ---------------------------------------------------------------------------
#  4. 过程脚手架：steps/checklist/resources（契约 §2 + 规则 16）
# ---------------------------------------------------------------------------
def audit_scaffold(spec: dict, idx: int, pkg: Path, rep: Report) -> None:
    tag = f"stage[{idx}] {spec.get('stage_key') or spec.get('milestone_key') or '?'}"
    steps = spec.get("steps") or []
    if not (3 <= len(steps) <= 7):
        rep.err(f"{tag}: steps 数量={len(steps)}，须 3-7")
    oi = [s.get("order_index") for s in steps]
    if oi != sorted(oi) or oi != list(range(1, len(steps) + 1)):
        rep.err(f"{tag}: steps order_index 须为 1..n 升序（当前 {oi}）")
    for s in steps:
        stag = f"{tag} step{s.get('order_index')}"
        desc = (s.get("description") or "").strip()
        if len(desc) < 12:
            rep.err(f"{stag} 「{s.get('title')}」: description 缺失或空泛（{len(desc)} 字符）")
        elif desc == (s.get("title") or "").strip():
            rep.err(f"{stag}: description 只是复述 title")
        em = s.get("estimated_minutes")
        if not isinstance(em, int) or em <= 0:
            rep.err(f"{stag}: estimated_minutes 须为正整数（当前 {em!r}）")
        res = s.get("resources") or []
        if len(res) > 3:
            rep.err(f"{stag}: resources={len(res)}，上限 3")
        for r in res:
            if r.get("type") not in RESOURCE_TYPES:
                rep.err(f"{stag}: resource type 非法 {r.get('type')!r}")
            if not r.get("title"):
                rep.err(f"{stag}: resource 缺 title")
            if r.get("type") == "package_file":
                rel = r.get("file")
                if not rel or not (pkg / rel).is_file():
                    rep.err(f"{stag}: package_file 缺失 -> {rel}")
            elif r.get("type") == "external" and not r.get("url"):
                rep.err(f"{stag}: external resource 缺 url")
    cl = spec.get("checklist") or []
    if not cl:
        rep.err(f"{tag}: checklist 为空（至少 1 项自检）")
    joined = " ".join(x.get("text", "") for x in cl if isinstance(x, dict))
    if "AI" not in joined:
        rep.err(f"{tag}: checklist 未含 AI 互动记录项（规则 3 硬门）")
    if "反思" not in joined:
        rep.err(f"{tag}: checklist 未含个人分析/反思项（规则 3 硬门）")
    if not spec.get("guide_file"):
        rep.err(f"{tag}: 缺少 guide_file")
    else:
        gf = pkg / spec["guide_file"]
        if not gf.is_file():
            rep.err(f"{tag}: guide_file 不存在 -> {spec['guide_file']}")
        elif len(gf.read_text(encoding='utf-8').strip()) < 400:
            rep.warn(f"{tag}: guide_file 仅 {len(gf.read_text(encoding='utf-8').strip())} 字符")


def audit_submission_fields(spec: dict, idx: int, rep: Report) -> None:
    fields = spec.get("submission_fields")
    if fields is None:
        return
    tag = f"stage[{idx}] {spec.get('stage_key') or spec.get('milestone_key') or '?'}"
    if not isinstance(fields, list):
        rep.err(f"{tag}: submission_fields 必须是对象数组")
        return
    keys: set[str] = set()
    required_count = 0
    for i, field in enumerate(fields):
        ftag = f"{tag}.submission_fields[{i}]"
        if not isinstance(field, dict):
            rep.err(f"{ftag} 必须是对象")
            continue
        key = field.get("key")
        if not isinstance(key, str) or not key.strip():
            rep.err(f"{ftag}.key 必须是非空字符串")
        elif key in keys:
            rep.err(f"{ftag}.key 重复：{key}")
        else:
            keys.add(key)
        if field.get("type") not in SUBMISSION_FIELD_TYPES:
            rep.err(f"{ftag}.type 非法：{field.get('type')!r}（允许 {sorted(SUBMISSION_FIELD_TYPES)}）")
        if field.get("required") is True:
            required_count += 1
        title = field.get("title") if isinstance(field.get("title"), str) else ""
        guidance = field.get("guidance") if isinstance(field.get("guidance"), str) else ""
        if isinstance(key, str) and (key in AI_META_FIELD_KEYS or (
            key == "reflection" and any(word in f"{title} {guidance}" for word in ("AI", "反思", "reflection"))
        )):
            rep.err(f"{ftag}: {key!r} 属于 AI/反思元数据；请改用 ai_collab_requirement（以及/或 thinking_requirement），不要放入 submission_fields")
    if required_count > MAX_REQUIRED_SUBMISSION_FIELDS:
        rep.err(
            f"{tag}: submission_fields 有 {required_count} 个 required 字段，领域交付字段上限为 {MAX_REQUIRED_SUBMISSION_FIELDS}；"
            "请将非核心字段设为 optional，并将 AI 协作证据配置在 ai_collab_requirement，而不是 submission_fields"
        )


def audit_ai_collab_requirement(spec: dict, idx: int, rep: Report) -> None:
    tag = f"stage[{idx}] {spec.get('stage_key') or spec.get('milestone_key') or '?'}"
    requirement = spec.get("ai_collab_requirement")
    evaluation_template = spec.get("evaluation_template") or {}
    dimensions = evaluation_template.get("dimensions") or [] if isinstance(evaluation_template, dict) else []
    uses_ai_collab = any(
        isinstance(dimension, dict) and dimension.get("key") == "ai_collaboration_quality"
        for dimension in dimensions
    )
    checklist = spec.get("checklist") or []
    checklist_mentions_ai = any(
        isinstance(item, dict) and isinstance(item.get("text"), str) and "AI" in item["text"]
        for item in checklist
    )

    if requirement is not None:
        if not isinstance(requirement, dict):
            rep.err(f"{tag}: ai_collab_requirement 必须是对象")
        else:
            allowed = {"require_on_formal_submit", "min_items", "max_items"}
            extra = set(requirement) - allowed
            if extra:
                rep.err(f"{tag}: ai_collab_requirement 含未知键 {sorted(extra)}")
            missing = allowed - set(requirement)
            if missing:
                rep.err(f"{tag}: ai_collab_requirement 缺少键 {sorted(missing)}")
            formal = requirement.get("require_on_formal_submit")
            if not isinstance(formal, bool):
                rep.err(f"{tag}: ai_collab_requirement.require_on_formal_submit 必须是布尔")
            minimum = requirement.get("min_items")
            maximum = requirement.get("max_items")
            if "min_items" in requirement and (
                not isinstance(minimum, int) or isinstance(minimum, bool) or not 1 <= minimum <= 2
            ):
                rep.err(f"{tag}: ai_collab_requirement.min_items 必须为 1–2 的整数")
            if "max_items" in requirement and (
                not isinstance(maximum, int) or isinstance(maximum, bool)
                or not 1 <= maximum <= 5
                or (isinstance(minimum, int) and not isinstance(minimum, bool) and maximum < minimum)
            ):
                rep.err(f"{tag}: ai_collab_requirement.max_items 必须为 min_items 至 5 的整数")
        formal_required = isinstance(requirement, dict) and requirement.get("require_on_formal_submit") is True
    else:
        formal_required = False

    if uses_ai_collab and not formal_required:
        rep.err(f"{tag}: 配置了 ai_collaboration_quality 但缺少有效的 ai_collab_requirement.require_on_formal_submit=true")
    elif checklist_mentions_ai and not formal_required:
        rep.warn(f"{tag}: checklist 提及 AI 协作；建议配置 ai_collab_requirement，将证据交由平台 ai_collab 收集")


# ---------------------------------------------------------------------------
#  5. 项目/练习：一课一毕业项目 + 练习是课堂练习（规则 15）
# ---------------------------------------------------------------------------
def audit_assignment(m: dict, pkg: Path, rep: Report) -> list[str]:
    asg = m.get("assignments") or []
    if len(asg) != 1:
        rep.err(f"assignments 数量={len(asg)}，发布门禁要求恰为 1 个核心项目")
        return []
    a = asg[0]
    for key in ("input_materials", "submission_requirements"):
        value = a.get(key)
        if value is not None and (
            not isinstance(value, list) or not all(isinstance(item, dict) for item in value)
        ):
            rep.err(f"assignments[0].{key} 必须是对象数组（不能使用原始字符串）")
    input_materials = a.get("input_materials")
    if isinstance(input_materials, list):
        for i, material in enumerate(input_materials):
            if not isinstance(material, dict):
                rep.err(f"assignments[0].input_materials[{i}] 必须是对象")

    specs = a.get("stage_specs") or a.get("milestone_specs") or []
    if len(specs) < 2:
        rep.err(f"阶段数量={len(specs)}，须 ≥2")
    keys = [_stage_key(s) for s in specs]
    for i, s in enumerate(specs):
        k = _stage_key(s)
        if not k:
            rep.err(f"stage[{i}] 缺少 stage_key")
        elif not SLUG.match(k):
            rep.err(f"stage[{i}] stage_key 「{k}」 不符合 ^[a-z][a-z0-9_]*$")
        elif re.match(r"^m[0-9a-f]{4,}$", k):
            rep.err(f"stage[{i}] stage_key 「{k}」 是十六进制残渣，须语义化")
        if keys.count(k) > 1:
            rep.err(f"stage[{i}] stage_key 重复: {k}")
        if not s.get("title") or not s.get("description"):
            rep.err(f"stage[{i}] {k}: 缺少 title/description")
        if not (s.get("rules") or []):
            rep.err(f"stage[{i}] {k}: rules 为空（至少 1 条验收规则）")
        audit_dimensions(s, i, rep)
        audit_review_skill(s, i, rep)
        audit_scaffold(s, i, pkg, rep)
        audit_submission_fields(s, i, rep)
        audit_ai_collab_requirement(s, i, rep)
    rub = a.get("rubric") or []
    if len(rub) < 3:
        rep.err(f"rubric 条目={len(rub)}，须 ≥3")
    rw = sum(r.get("weight") or 0 for r in rub)
    if abs(rw - 1.0) > EPS:
        rep.err(f"rubric weight 和={round(rw, 4)}，须为 1.0（平台 422）")
    sr = a.get("submission_requirements") or []
    if not sr:
        rep.err("submission_requirements 为空")
    valid_sr = [r for r in sr if isinstance(r, dict)] if isinstance(sr, list) else []
    for r in valid_sr:
        if r.get("required") is not True:
            rep.err(f"submission_requirements「{r.get('title')}」required 须为 true")
    srt = " ".join(r.get("title", "") for r in valid_sr if isinstance(r.get("title"), str))
    if "AI" not in srt:
        rep.err("submission_requirements 未含 AI 互动记录（规则 3 硬门）")
    if "反思" not in srt:
        rep.err("submission_requirements 未含个人分析/反思（规则 3 硬门）")
    return [k for k in keys if k]


def audit_review_skill(spec: dict, idx: int, rep: Report) -> None:
    """评价技能引用：必须为可移植 `<namespace>/<slug>@<tag>`，tag 不可为移动引用。"""
    tag = f"stage[{idx}] {spec.get('stage_key') or spec.get('milestone_key') or '?'}"
    raw = spec.get("review_skill")
    if not raw:
        rep.err(
            f"{tag}: 缺少 review_skill（应引用评价技能模板仓库，"
            "例如 platform/review-stage-template@v1）"
        )
        return
    if not isinstance(raw, str):
        rep.err(f"{tag}: review_skill 必须是字符串")
        return
    match = REVIEW_SKILL_RE.fullmatch(raw.strip())
    if not match:
        rep.err(
            f"{tag}: review_skill 格式非法：{raw!r}，"
            "应为 <namespace>/<slug>@<tag>（不接受 latest/main/HEAD）"
        )
        return
    if match.group("tag") in MOVING_TAGS:
        rep.err(f"{tag}: review_skill tag 不能是移动引用：{match.group('tag')!r}")
    repo_id = spec.get("review_skill_repo_id")
    if repo_id is not None and (
        isinstance(repo_id, bool) or not isinstance(repo_id, int) or repo_id <= 0
    ):
        rep.err(f"{tag}: review_skill_repo_id 必须是正整数（不可变仓锚点）")


def audit_practices(m: dict, chapter_titles: list[str], stage_keys: list[str], rep: Report) -> None:
    prs = m.get("practices") or []
    if not prs:
        rep.warn("无 practices（规则 15：标准课程应含课堂练习）")
        return
    practice_keys: list[str] = []
    for i, p in enumerate(prs):
        tag = f"practices[{i}] {p.get('title') or '<无标题>'}"
        pkey = p.get("practice_key")
        if not isinstance(pkey, str) or not pkey:
            rep.err(f"{tag}: 缺少 practice_key（course-repo-v1 文件名即逻辑键）")
        elif not STABLE_KEY_RE.fullmatch(pkey):
            rep.err(f"{tag}: practice_key 非法：{pkey!r}（须匹配 ^[a-z0-9][a-z0-9_-]*$）")
        else:
            practice_keys.append(pkey)
        if p.get("kind") not in PRACTICE_KINDS:
            rep.err(f"{tag}: kind 非法 {p.get('kind')!r}")
        if p.get("submission_mode") not in SUBMISSION_MODES:
            rep.err(f"{tag}: submission_mode 非法 {p.get('submission_mode')!r}")
        ct = p.get("chapter_title")
        if not ct:
            rep.err(f"{tag}: 缺少 chapter_title 锚点")
        elif ct not in chapter_titles:
            rep.err(f"{tag}: chapter_title「{ct}」未匹配任何章节标题")
        ck = p.get("contributes_to_stage_key") or p.get("contributes_to_milestone_key")
        if ck and ck not in stage_keys:
            rep.err(f"{tag}: contributes_to_stage_key「{ck}」不是真实 stage_key")
        if not (p.get("instruction") or "").strip():
            rep.err(f"{tag}: 缺少 instruction")
        if p.get("kind") == "evidence" and not p.get("expected_artifact"):
            rep.warn(f"{tag}: evidence 型练习建议给出 expected_artifact")
        fb = p.get("ai_feedback_template")
        if fb is not None and not (isinstance(fb, dict) and fb.get("focus")):
            rep.err(f"{tag}: ai_feedback_template 须为 {{focus: ...}} 或 null")
    dup_pk = {k for k in practice_keys if practice_keys.count(k) > 1}
    if dup_pk:
        rep.err(f"practice_key 重复：{sorted(dup_pk)}")


# ---------------------------------------------------------------------------
#  5.5 可选发布信息：tags / preparation_note / sessions（2026-10 导入扩展）
# ---------------------------------------------------------------------------
DELIVERY_MODES = {"online", "offline"}
MAX_SESSION_DATES = 400


def audit_extras(m: dict, rep: Report) -> None:
    tags = m.get("tags")
    if tags is not None:
        if not isinstance(tags, list) or not all(isinstance(t, str) and t.strip() for t in tags):
            rep.err("tags 须为非空字符串数组")
    note = m.get("preparation_note")
    if note is not None and (not isinstance(note, str) or len(note) > 500):
        rep.err(f"preparation_note 须为 ≤500 字符的字符串（当前 {len(note or '')} 字符）")
    if m.get("category") is not None:
        rep.err("manifest 含 category——该字段已废弃（列已删除），请改用 tags")
    for i, s in enumerate(m.get("sessions") or []):
        tag = f"sessions[{i}]"
        if s.get("id"):
            rep.warn(f"{tag}: 携带 id 会被忽略（平台生成期次 id）")
        if not s.get("start_date") or not s.get("end_date"):
            rep.err(f"{tag}: 缺少 start_date/end_date")
        if s.get("delivery_mode") not in (None, "online", "offline"):
            rep.err(f"{tag}: delivery_mode 非法 {s.get('delivery_mode')!r}（仅 online/offline）")
        dates = s.get("session_dates") or []
        if len(dates) > MAX_SESSION_DATES:
            rep.err(f"{tag}: session_dates 超上限 {MAX_SESSION_DATES}")
        if dates and not (s.get("schedule_start_time") and s.get("schedule_end_time")):
            rep.err(f"{tag}: 带了 session_dates 必须同时给 schedule_start_time/schedule_end_time")
        if (s.get("meeting_url") and s.get("delivery_mode") != "online") or (
            s.get("location") and s.get("delivery_mode") != "offline"
        ):
            rep.warn(f"{tag}: meeting_url/location 与 delivery_mode 不匹配")


# ---------------------------------------------------------------------------
#  5.6 交互引导层（interaction v1 + prompts[]）
# ---------------------------------------------------------------------------
INTERACTION_MODES = {"none", "reflection", "text", "link", "attachment"}
GENERATION_TYPES = {"text", "image", "audio", "video"}
REFLECTION_FIELD_TYPES = {"single_select", "confirm", "textarea"}


def _audit_prompt(prompt: object, tag: str, prompt_keys: set[str], rep: Report) -> None:
    if not isinstance(prompt, dict):
        rep.err(f"{tag}.prompt 必须是对象")
        return
    text = prompt.get("text")
    ref = prompt.get("ref")
    if isinstance(text, str) and text.strip():
        return
    if isinstance(ref, str) and ref.strip():
        if not ref.startswith("prompt:"):
            rep.err(f"{tag}.prompt.ref 非法（应为 prompt:<key>@<version>）：{ref!r}")
            return
        key = ref[len("prompt:"):].split("@", 1)[0]
        if key not in prompt_keys:
            rep.err(f"{tag}.prompt.ref 指向不存在的 prompts key：{key}")
        return
    rep.err(f"{tag}.prompt 必须有非空 text 或 ref")


def _audit_interaction(
    cfg: object, tag: str, prompt_keys: set[str], rep: Report,
    field_keys: set[str] | None = None,
) -> None:
    if cfg is None:
        return
    if not isinstance(cfg, dict):
        rep.err(f"{tag}.interaction 必须是对象")
        return
    if cfg.get("schema_version") != 1:
        rep.err(f"{tag}.interaction.schema_version 必须为 1")
    if not isinstance(cfg.get("enabled"), bool):
        rep.err(f"{tag}.interaction.enabled 必须是布尔")
    if cfg.get("default_mode", "full") not in {"full", "guided"}:
        rep.err(f"{tag}.interaction.default_mode 必须是 full/guided")
    steps = cfg.get("steps")
    if cfg.get("enabled") and (not isinstance(steps, list) or not steps):
        rep.err(f"{tag}.interaction.steps 启用时必须是非空数组")
        steps = []
    seen_steps: set[str] = set()
    for i, step in enumerate(steps or []):
        stag = f"{tag}.interaction.steps[{i}]"
        if not isinstance(step, dict):
            rep.err(f"{stag} 必须是对象")
            continue
        key = step.get("key")
        if not isinstance(key, str) or not key.strip():
            rep.err(f"{stag}.key 必填")
        elif key in seen_steps:
            rep.err(f"{stag}.key 重复：{key}")
        else:
            seen_steps.add(key)
        if "ai_guided" in step and not isinstance(step["ai_guided"], bool):
            rep.err(f"{stag}.ai_guided 必须是布尔")
        options = step.get("options") or []
        if not isinstance(options, list):
            rep.err(f"{stag}.options 必须是数组")
            options = []
        seen_opt: set[str] = set()
        for j, opt in enumerate(options):
            if not isinstance(opt, dict) or not isinstance(opt.get("id"), str) or not isinstance(opt.get("label"), str):
                rep.err(f"{stag}.options[{j}] 必须含 string id/label")
                continue
            if opt["id"] in seen_opt:
                rep.err(f"{stag}.options id 重复：{opt['id']}")
            seen_opt.add(opt["id"])
        if "prompt" in step:
            _audit_prompt(step["prompt"], stag, prompt_keys, rep)
        # 设计门禁（2026-10-21）：可执行性——学员必须知道要做什么、且有动作可做
        q = step.get("question")
        if not (isinstance(q, str) and q.strip()):
            rep.err(f"{stag}.question 缺失（学员须知道当前要做什么）")
        if not step.get("ai_guided") and not options and not step.get("allow_other"):
            rep.err(f"{stag} 无 options、未开 allow_other 且非 ai_guided——学员无可执行动作")
        mt = step.get("maps_to")
        if mt is not None:
            if not isinstance(mt, str) or not mt.strip():
                rep.err(f"{stag}.maps_to 必须是非空字符串")
            elif field_keys is None:
                rep.err(f"{stag}.maps_to 仅阶段交互支持（练习交互 v1 不做字段映射）")
            elif mt not in field_keys:
                rep.err(f"{stag}.maps_to 目标字段不存在：{mt}（须为同一阶段 submission_fields 的 key）")
    # fallback 纪律：启用后 AI 不可用时学员仍须能凭静态步骤完成
    if cfg.get("enabled"):
        fb = cfg.get("fallback")
        if not (isinstance(fb, dict) and isinstance(fb.get("text"), str) and fb["text"].strip()):
            rep.err(f"{tag}.interaction 启用时必须提供 fallback.text（AI 不可用时学员仍可凭静态步骤完成）")
    reflection = cfg.get("reflection")
    if reflection is not None:
        if not isinstance(reflection, dict):
            rep.err(f"{tag}.interaction.reflection 必须是对象")
        else:
            fields = reflection.get("fields") or []
            if not isinstance(fields, list):
                rep.err(f"{tag}.interaction.reflection.fields 必须是数组")
                fields = []
            for i, field in enumerate(fields):
                ftag = f"{tag}.interaction.reflection.fields[{i}]"
                if not isinstance(field, dict):
                    rep.err(f"{ftag} 必须是对象")
                    continue
                ftype = field.get("type")
                if ftype not in REFLECTION_FIELD_TYPES:
                    rep.err(f"{ftag}.type 非法：{ftype!r}")
                if ftype == "single_select" and not field.get("options"):
                    rep.err(f"{ftag} single_select 必须有 options")
    submission = cfg.get("submission")
    if submission is not None:
        if not isinstance(submission, dict):
            rep.err(f"{tag}.interaction.submission 必须是对象")
        else:
            mode = submission.get("mode", "none")
            if mode not in INTERACTION_MODES:
                rep.err(f"{tag}.interaction.submission.mode 非法：{mode!r}")
            for i, field in enumerate(submission.get("fields") or []):
                ftype = field.get("generation") if isinstance(field, dict) else None
                if ftype is not None and ftype not in GENERATION_TYPES:
                    rep.err(f"{tag}.interaction.submission.fields[{i}].generation 非法：{ftype!r}")


def audit_interaction(m: dict, rep: Report) -> None:
    prompts = m.get("prompts") or []
    prompt_keys: set[str] = set()
    if not isinstance(prompts, list):
        rep.err("prompts 必须是数组")
        prompts = []
    for i, item in enumerate(prompts):
        ptag = f"prompts[{i}]"
        if not isinstance(item, dict):
            rep.err(f"{ptag} 必须是对象")
            continue
        key = item.get("key")
        if not isinstance(key, str) or not key.strip():
            rep.err(f"{ptag}.key 必填")
        elif key in prompt_keys:
            rep.err(f"{ptag}.key 重复：{key}")
        else:
            prompt_keys.add(key)
        if not isinstance(item.get("text"), str) or not item["text"].strip():
            rep.err(f"{ptag}.text 必填")

    for i, p in enumerate(m.get("practices") or []):
        if isinstance(p, dict):
            _audit_interaction(p.get("interaction"), f"practices[{i}]", prompt_keys, rep, field_keys=None)
    for ai, a in enumerate(m.get("assignments") or []):
        if not isinstance(a, dict):
            continue
        for mi, spec in enumerate(a.get("stage_specs") or a.get("milestone_specs") or []):
            if isinstance(spec, dict):
                fkeys = {
                    f.get("key") for f in (spec.get("submission_fields") or [])
                    if isinstance(f, dict) and isinstance(f.get("key"), str)
                }
                _audit_interaction(
                    spec.get("interaction"),
                    f"assignments[{ai}].stage_specs[{mi}]",
                    prompt_keys, rep, field_keys=fkeys,
                )


# ---------------------------------------------------------------------------
#  入口
# ---------------------------------------------------------------------------
def audit(pkg: Path) -> Report:
    loaded = _load(pkg)
    if loaded is None:
        return Report(pkg.name)
    m, rep = loaded
    if not m.get("title"):
        rep.err("manifest 缺少 title")
    from content_quality import audit_content_quality

    for msg in audit_content_quality(pkg, m):
        rep.err(msg)
    audit_ids(m, rep)
    titles = audit_chapters(m, pkg, rep)
    keys = audit_assignment(m, pkg, rep)
    audit_practices(m, titles, keys, rep)
    audit_interaction(m, rep)
    audit_extras(m, rep)
    rep.dump()
    return rep


def main(argv: list[str]) -> int:
    args = argv[1:]
    if not args:
        print(__doc__)
        return 2
    if args == ["--all"]:
        root = Path(__file__).resolve().parents[3] / "mindastra-content" / "course-packages"
        if not root.is_dir():
            root = Path(__file__).resolve().parents[3] / "content" / "course-packages"
        pkgs = sorted(p for p in root.iterdir() if (p / "course.json").is_file())
    else:
        pkgs = [Path(a) for a in args]
    reps = [audit(p) for p in pkgs]
    errs = sum(len(r.errors) for r in reps)
    warns = sum(len(r.warns) for r in reps)
    print(f"\n总计：{len(reps)} 个课程包，{errs} error(s)，{warns} warning(s)")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
