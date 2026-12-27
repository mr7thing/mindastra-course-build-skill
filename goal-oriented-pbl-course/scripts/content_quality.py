"""课程内容质量规则（引导式交互 / 阶段训练证据 / 阶段术语）。

格式合规之外的最低内容要求；审计器把返回值当 ERROR 输出。
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

OLD_TERM_RE = re.compile(r"里程碑|milestone", re.IGNORECASE)
TEXT_EXT = {".md", ".html", ".htm", ".js", ".css", ".txt", ".json", ".yaml", ".yml"}
THINKING_FIELDS = {"problem_statement", "key_basis"}
MIN_STEPS = 3


def _strings(obj: Any, path: str = ""):
    if isinstance(obj, dict):
        for key, value in obj.items():
            yield (f"{path}.{key}" if path else key), f"{path}.{key}" if path else str(key)
            yield from _strings(value, f"{path}.{key}" if path else key)
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            yield from _strings(value, f"{path}[{index}]")
    elif isinstance(obj, str):
        yield path, obj


def _check_interaction(cfg, tag, *, field_keys, required_key, practice_mode):
    errors = []
    if not isinstance(cfg, dict):
        return [f"{tag}: 缺少引导式交互 interaction"]
    if cfg.get("enabled") is not True:
        errors.append(f"{tag}: interaction.enabled 必须为 true")
    if cfg.get("default_mode") != "guided":
        errors.append(f"{tag}: interaction.default_mode 必须为 guided")
    if not isinstance((cfg.get("fallback") or {}).get("text"), str) or not (cfg.get("fallback") or {})["text"].strip():
        errors.append(f"{tag}: interaction 缺少 fallback.text")
    steps = cfg.get("steps")
    if not isinstance(steps, list) or len(steps) < MIN_STEPS:
        errors.append(f"{tag}: interaction.steps 至少 {MIN_STEPS} 步")
        return errors
    keys = set()
    has_ai_prompt = False
    has_required = False
    for index, step in enumerate(steps):
        stag = f"{tag}.steps[{index}]"
        if not isinstance(step, dict):
            errors.append(f"{stag}: 必须是对象")
            continue
        key = step.get("key")
        if not isinstance(key, str) or not key.strip():
            errors.append(f"{stag}: 缺少 key")
        elif key in keys:
            errors.append(f"{stag}: key 重复：{key}")
        else:
            keys.add(key)
        if not isinstance(step.get("question"), str) or not step["question"].strip():
            errors.append(f"{stag}: 缺少可读的 question")
        if not step.get("options") and not step.get("allow_other") and step.get("ai_guided") is not True:
            errors.append(f"{stag}: 无可执行动作（options / allow_other / ai_guided 至少一项）")
        prompt = step.get("prompt") if isinstance(step.get("prompt"), dict) else {}
        prompt_text = prompt.get("text") if isinstance(prompt.get("text"), str) else ""
        if step.get("ai_guided") is True:
            if not prompt_text.strip():
                errors.append(f"{stag}: ai_guided 步骤缺少内联 prompt.text")
            else:
                has_ai_prompt = True
        if required_key and key == required_key:
            has_required = True
            if step.get("ai_guided") is not True or not prompt_text.strip():
                errors.append(f"{stag}: 必须为 ai_guided 且带内联 prompt.text（判断证据步骤）")
        maps_to = step.get("maps_to")
        if maps_to is not None:
            if practice_mode is not None:
                errors.append(f"{stag}: 练习交互不支持 maps_to")
            elif maps_to not in field_keys:
                errors.append(f"{stag}: maps_to 指向不存在的 submission_fields 键：{maps_to}")
    if not has_ai_prompt:
        errors.append(f"{tag}: 至少要有一个带内联 prompt.text 的 ai_guided 步骤")
    if required_key and not has_required:
        errors.append(f"{tag}: 缺少必需步骤 key={required_key!r}")
    if practice_mode is not None:
        sub = cfg.get("submission") if isinstance(cfg.get("submission"), dict) else {}
        if sub.get("mode") != practice_mode:
            errors.append(f"{tag}: interaction.submission.mode 必须等于 submission_mode")
    return errors


def audit_content_quality(pkg: Path, manifest: dict) -> list[str]:
    errors: list[str] = []

    for path, text in _strings(manifest):
        if OLD_TERM_RE.search(text) or OLD_TERM_RE.search(path):
            errors.append(f"仍使用旧术语「里程碑/milestone」（{path}）")
    for path in sorted(pkg.rglob("*")):
        if not path.is_file() or path.name.endswith(".zip"):
            continue
        rel = path.relative_to(pkg).as_posix()
        if OLD_TERM_RE.search(rel):
            errors.append(f"文件名仍使用旧术语：{rel}")
            continue
        if path.suffix.lower() not in TEXT_EXT:
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if OLD_TERM_RE.search(content):
            errors.append(f"文件仍使用旧术语「里程碑/milestone」：{rel}")

    for assignment in manifest.get("assignments") or []:
        for spec in assignment.get("stage_specs") or []:
            key = spec.get("stage_key") or "?"
            tag = f"stage {key}"
            tr = spec.get("thinking_requirement")
            if not isinstance(tr, dict) or tr.get("require_on_formal_submit") is not True:
                errors.append(f"{tag}: 必须开启 thinking_requirement.require_on_formal_submit")
            elif not THINKING_FIELDS <= set(tr.get("required_fields") or []):
                errors.append(f"{tag}: thinking_requirement.required_fields 必须含 problem_statement/key_basis")
            ac = spec.get("ai_collab_requirement")
            if not isinstance(ac, dict) or ac.get("require_on_formal_submit") is not True:
                errors.append(f"{tag}: 必须开启 ai_collab_requirement.require_on_formal_submit")
            template = spec.get("evaluation_template") or {}
            dims = template.get("dimensions") or []
            keys = [d.get("key") for d in dims if isinstance(d, dict)]
            if "decision_quality" not in keys:
                errors.append(f"{tag}: 评价模板必须含 decision_quality 维度")
            if not any("思考" in str(p) for p in spec.get("rules") or []):
                errors.append(f"{tag}: rules 未要求结构化思考证据")
            if not any(
                isinstance(x, dict) and "思考" in (x.get("text") or "")
                for x in spec.get("checklist") or []
            ):
                errors.append(f"{tag}: checklist 未含思考证据自检项")
            if "思考" not in str(template.get("core_comment_prompt") or ""):
                errors.append(f"{tag}: core_comment_prompt 未要求评价思考层")
            field_keys = {
                f.get("key") for f in spec.get("submission_fields") or []
                if isinstance(f, dict) and isinstance(f.get("key"), str)
            }
            errors.extend(_check_interaction(
                spec.get("interaction"), f"{tag} interaction", field_keys=field_keys,
                required_key="judgment_evidence", practice_mode=None,
            ))
    for practice in manifest.get("practices") or []:
        key = practice.get("practice_key") or "?"
        errors.extend(_check_interaction(
            practice.get("interaction"), f"practice {key} interaction",
            field_keys=set(), required_key="judgment_trace",
            practice_mode=practice.get("submission_mode") or "none",
        ))
    return errors
