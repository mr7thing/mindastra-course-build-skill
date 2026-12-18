#!/usr/bin/env python3
"""判断链确定性校验（judgment-chain-extractor）。

用法：
    python3 validate_chain.py <round-ledger.json> <judgment-chain.json> [provenance.json]

退出码：0 = 可提交；1 = 存在 ERROR（必须修）；2 = 用法/IO 错误。

设计纪律：**全部确定性**——没有 LLM、没有阈值、没有概率判定。
平台侧字段与限长逐字镜像自 Mindastra 仓：
  - backend/app/schemas/work_process_note.py（thinking）
  - backend/app/schemas/ai_collab.py（ai_collab）
两处都是 extra="forbid"：未知键在平台会 422，这里先拦。
"""
from __future__ import annotations

import json
import re
import sys

# ---------------------------------------------------------------- 平台约束镜像
THINKING_KEYS = ("problem_statement", "key_basis", "alternatives")
THINKING_MAX = {"problem_statement": 500, "key_basis": 500}
ALT_MAX_ITEMS = 3
ALT_TITLE_MAX = 200
ALT_WHY_NOT_MAX = 500

AI_COLLAB_KEYS = ("intent", "options", "choice", "prediction", "verify")
AI_COLLAB_REQUIRED = ("intent", "options", "choice")
AI_COLLAB_MAX = {
    "intent": 1000, "options": 2000, "choice": 2000,
    "prediction": 1000, "verify": 1000,
}
AI_COLLAB_ITEMS_HARD_MAX = 5     # 阶段配置 max_items 的上界
AI_COLLAB_ITEMS_SOFT_MAX = 2     # 平台默认 max_items

REACTION_TYPES = {"adopt", "modify", "reject", "ask_more", "none"}
JUDGMENT_KINDS = {"framing", "tradeoff", "evidence", "verification", "risk"}
CHAIN_TOP_KEYS = {"deliverable_content", "thinking", "ai_collab", "fields"}
FIELD_KEY_RE = re.compile(r"^[a-z][a-z0-9_]*$")

EVAL_WORDS = ("很好", "不错", "有潜力", "优秀", "挺好", "很棒", "比较合理")
# 红线：「又问了一遍 AI」不是外部锚
WEAK_VERIFY = ("又问了一遍", "又问了 ai", "再问了一次 ai", "问了 ai 一遍", "ai 说", "看起来对", "感觉对")
NOT_FOUND = ("未找到", "未验证", "（未找到）")


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warns: list[str] = []

    def error(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warns.append(msg)

    def dump(self) -> None:
        for m in self.warns:
            print(f"  WARN   {m}")
        for m in self.errors:
            print(f"  ERROR  {m}")
        print(f"\n{len(self.errors)} error / {len(self.warns)} warning")


def load(path: str):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except OSError as exc:
        print(f"读取失败：{path}（{exc}）", file=sys.stderr)
        sys.exit(2)
    except json.JSONDecodeError as exc:
        print(f"JSON 非法：{path}（{exc}）", file=sys.stderr)
        sys.exit(2)


def is_text(value) -> bool:
    return isinstance(value, str)


def filled(value) -> bool:
    return is_text(value) and value.strip() != ""


def looks_not_found(value) -> bool:
    return is_text(value) and any(token in value for token in NOT_FOUND)


# ---------------------------------------------------------------- 账本校验
def check_ledger(ledger: dict, rep: Report) -> set[int]:
    """返回账本里存在的轮次号集合。"""
    rounds_n: set[int] = set()

    intent = ledger.get("declared_intent")
    if not isinstance(intent, dict):
        rep.error("账本缺少 declared_intent：人必须先写意图，再让 AI 提炼")
    else:
        if intent.get("written_by") != "human":
            rep.error("declared_intent.written_by 必须是 human（意图不能由 AI 代写）")
        if intent.get("written_before_extraction") is not True:
            rep.error("declared_intent.written_before_extraction 必须为 true（必须在提炼之前写）")
        if not filled(intent.get("text")):
            rep.error("declared_intent.text 为空")

    rounds = ledger.get("rounds")
    if not isinstance(rounds, list) or not rounds:
        rep.error("账本 rounds 必须是非空数组")
        return rounds_n

    for index, rnd in enumerate(rounds):
        tag = f"第 {index + 1} 轮"
        if not isinstance(rnd, dict):
            rep.error(f"{tag}必须是对象")
            continue
        n = rnd.get("n")
        if n != index + 1:
            rep.error(f"{tag}的 n={n!r} 不连续（应为 {index + 1}）：轮次不可合并、不可重排")
        if isinstance(n, int):
            rounds_n.add(n)

        ask = rnd.get("human_ask")
        resp = rnd.get("ai_response")
        if not filled(ask):
            rep.error(f"{tag}缺 human_ask（本轮无人类输入也要写明）")
        if not filled(resp):
            rep.error(f"{tag}缺 ai_response")

        reaction = rnd.get("human_reaction") or {}
        if not isinstance(reaction, dict):
            rep.error(f"{tag}的 human_reaction 必须是对象")
            reaction = {}
        rtype = reaction.get("type")
        if rtype not in REACTION_TYPES:
            rep.error(f"{tag}的 human_reaction.type={rtype!r} 非法（只允许 {sorted(REACTION_TYPES)}）")
        note = reaction.get("note")
        if rtype == "modify" and not filled(note):
            rep.error(f"{tag}标了 modify 却没写 note：改了什么、为什么改，就是判断本身")

        judgment = rnd.get("judgment") or {}
        if not isinstance(judgment, dict):
            rep.error(f"{tag}的 judgment 必须是对象")
            judgment = {}
        if judgment.get("present") is True:
            quote = judgment.get("quote")
            if not filled(quote):
                rep.error(f"{tag}标了有判断却没给 quote（必须抄原文）")
            else:
                haystack = f"{ask if is_text(ask) else ''}\n{note if is_text(note) else ''}"
                if quote not in haystack:
                    rep.error(
                        f"{tag}的 judgment.quote 无法在本轮 human_ask / human_reaction.note 中找到："
                        "出处不可编造"
                    )
            if judgment.get("kind") not in JUDGMENT_KINDS:
                rep.error(f"{tag}的 judgment.kind={judgment.get('kind')!r} 非法（只允许 {sorted(JUDGMENT_KINDS)}）")

        anchor = rnd.get("evidence_anchor")
        if anchor is not None and not filled(anchor):
            rep.error(f"{tag}的 evidence_anchor 写了却为空（没有外部锚就写 null）")
        if is_text(anchor) and any(token in anchor.lower() for token in WEAK_VERIFY):
            rep.error(f"{tag}的 evidence_anchor 不是外部锚：{anchor!r}")

    return rounds_n


# ---------------------------------------------------------------- 判断链校验
def check_thinking(thinking, rep: Report) -> None:
    if thinking is None:
        return
    if not isinstance(thinking, dict):
        rep.error("thinking 必须是对象")
        return
    unknown = set(thinking) - set(THINKING_KEYS)
    if unknown:
        rep.error(f"thinking 含未知字段：{sorted(unknown)}（平台 extra=forbid，会 422）")
    for key, limit in THINKING_MAX.items():
        value = thinking.get(key)
        if value is None:
            continue
        if not is_text(value):
            rep.error(f"thinking.{key} 必须是文字")
        elif len(value) > limit:
            rep.error(f"thinking.{key} 超长：{len(value)} > {limit}")

    alts = thinking.get("alternatives")
    if alts is None:
        return
    if not isinstance(alts, list):
        rep.error("thinking.alternatives 必须是数组")
        return
    if len(alts) > ALT_MAX_ITEMS:
        rep.error(f"thinking.alternatives 最多 {ALT_MAX_ITEMS} 条，当前 {len(alts)}")
    for i, alt in enumerate(alts):
        tag = f"thinking.alternatives[{i}]"
        if not isinstance(alt, dict):
            rep.error(f"{tag} 必须是对象")
            continue
        unknown = set(alt) - {"title", "why_not"}
        if unknown:
            rep.error(f"{tag} 含未知字段：{sorted(unknown)}")
        title = alt.get("title")
        if not filled(title):
            rep.error(f"{tag}.title 必填")
        elif len(title) > ALT_TITLE_MAX:
            rep.error(f"{tag}.title 超长：{len(title)} > {ALT_TITLE_MAX}")
        why_not = alt.get("why_not", "")
        if not is_text(why_not):
            rep.error(f"{tag}.why_not 必须是文字")
        elif len(why_not) > ALT_WHY_NOT_MAX:
            rep.error(f"{tag}.why_not 超长：{len(why_not)} > {ALT_WHY_NOT_MAX}")


def check_ai_collab(ai_collab, rep: Report) -> None:
    if ai_collab is None:
        rep.error("缺 ai_collab：AI 协作裁决是平台级证据，不是可选项")
        return
    if not isinstance(ai_collab, list):
        rep.error("ai_collab 必须是数组")
        return
    if not ai_collab:
        rep.error("ai_collab 不能为空数组（至少 1 条）")
    if len(ai_collab) > AI_COLLAB_ITEMS_HARD_MAX:
        rep.error(f"ai_collab 最多 {AI_COLLAB_ITEMS_HARD_MAX} 条，当前 {len(ai_collab)}")
    elif len(ai_collab) > AI_COLLAB_ITEMS_SOFT_MAX:
        rep.warn(f"ai_collab 有 {len(ai_collab)} 条，超过平台默认 max_items=2（确认阶段配置）")

    for i, item in enumerate(ai_collab):
        tag = f"ai_collab[{i}]"
        if not isinstance(item, dict):
            rep.error(f"{tag} 必须是对象")
            continue
        unknown = set(item) - set(AI_COLLAB_KEYS)
        if unknown:
            rep.error(f"{tag} 含未知字段：{sorted(unknown)}（平台 extra=forbid，会 422）")
        for key in AI_COLLAB_KEYS:
            value = item.get(key, "" if key not in AI_COLLAB_REQUIRED else None)
            if value is None:
                rep.error(f"{tag}.{key} 必填")
                continue
            if not is_text(value):
                rep.error(f"{tag}.{key} 必须是文字")
                continue
            if key in AI_COLLAB_REQUIRED and not value.strip():
                rep.error(f"{tag}.{key} 必填")
            if len(value) > AI_COLLAB_MAX[key]:
                rep.error(f"{tag}.{key} 超长：{len(value)} > {AI_COLLAB_MAX[key]}")
        verify = item.get("verify", "")
        if filled(verify) and any(token in verify.lower() for token in WEAK_VERIFY):
            rep.error(f"{tag}.verify 不是外部锚：{verify!r}（问真人/查数据/实测/找反例）")


def check_fields(fields, rep: Report) -> None:
    if fields is None:
        return
    if not isinstance(fields, dict):
        rep.error("fields 必须是对象")
        return
    for key in fields:
        if not FIELD_KEY_RE.match(key):
            rep.error(f"fields 的 key {key!r} 不合规（必须 ^[a-z][a-z0-9_]*$）")


def check_chain(chain: dict, rep: Report) -> None:
    unknown = set(chain) - CHAIN_TOP_KEYS
    if unknown:
        rep.error(f"提交载荷含未知顶层字段：{sorted(unknown)}（provenance 必须走 sidecar，不能进载荷）")
    if "provenance" in chain:
        rep.error("provenance 不能放进提交载荷（平台 extra=forbid）")
    if not filled(chain.get("deliverable_content")):
        rep.warn("deliverable_content 为空：正文缺失，读者只能看到结构化字段")

    check_thinking(chain.get("thinking"), rep)
    check_ai_collab(chain.get("ai_collab"), rep)
    check_fields(chain.get("fields"), rep)

    # E 的 prediction 与 C 的 prediction 不许合并
    ai_collab = chain.get("ai_collab") or []
    fields = chain.get("fields") or {}
    c_prediction = fields.get("prediction")
    if filled(c_prediction) and isinstance(ai_collab, list):
        for i, item in enumerate(ai_collab):
            if isinstance(item, dict) and item.get("prediction") == c_prediction:
                rep.error(
                    f"ai_collab[{i}].prediction 与 fields.prediction 文本相同："
                    "E 记「预判 AI 会在哪错」，C 记「预判现实」，不许合并"
                )


# ---------------------------------------------------------------- 出处校验
def resolve_path(chain: dict, path: str):
    """按 'thinking.alternatives[0].why_not' / 'ai_collab[0].choice' / 'fields.key' 取值。"""
    node = chain
    # 保留 name[idx] 作为一个 token：不能按 [ ] 拆开，否则 alternatives[0] 会碎成两段
    for token in re.findall(r"[A-Za-z_][A-Za-z0-9_]*(?:\[\d+\])?", path):
        match = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)\[(\d+)\]", token)
        if match:
            key, idx = match.group(1), int(match.group(2))
            if not isinstance(node, dict) or key not in node:
                return None, False
            seq = node[key]
            if not isinstance(seq, list) or idx >= len(seq):
                return None, False
            node = seq[idx]
        else:
            if not isinstance(node, dict) or token not in node:
                return None, False
            node = node[token]
    return node, True


def check_provenance(chain: dict, prov, rounds_n: set[int], rep: Report) -> None:
    if prov is None:
        rep.error("缺 provenance.json：出处不可核对（每个必填字段都必须能回指轮次）")
        return
    if not isinstance(prov, dict):
        rep.error("provenance 必须是对象")
        return

    referenced: set[str] = set()
    for path, refs in prov.items():
        if path == "gaps":
            continue
        _, exists = resolve_path(chain, path)
        if not exists:
            rep.error(f"provenance 指向不存在的字段：{path}")
            continue
        referenced.add(path)
        if not isinstance(refs, list) or not refs:
            rep.error(f"provenance[{path}] 必须是非空轮次数组")
            continue
        for ref in refs:
            match = re.fullmatch(r"r(\d+)", str(ref))
            if not match:
                rep.error(f"provenance[{path}] 的轮次引用 {ref!r} 格式非法（应形如 r3）")
            elif int(match.group(1)) not in rounds_n:
                rep.error(f"provenance[{path}] 引用了账本里不存在的轮次：{ref}")

    gaps = prov.get("gaps") or []
    if not isinstance(gaps, list):
        rep.error("provenance.gaps 必须是数组")
        gaps = []
    gap_fields = set()
    for i, gap in enumerate(gaps):
        if not isinstance(gap, dict) or not filled(gap.get("field")):
            rep.error(f"gaps[{i}] 必须含 field")
            continue
        gap_fields.add(gap["field"])
        if not filled(gap.get("reason")):
            rep.error(f"gaps[{i}] 缺 reason：为什么这一步没做")

    # 每个必填字段要么有出处，要么登记在 gaps
    required_paths = ["thinking.problem_statement", "thinking.key_basis"]
    ai_collab = chain.get("ai_collab") or []
    if isinstance(ai_collab, list):
        for i, item in enumerate(ai_collab):
            if isinstance(item, dict):
                for key in AI_COLLAB_REQUIRED:
                    required_paths.append(f"ai_collab[{i}].{key}")

    for path in required_paths:
        value, exists = resolve_path(chain, path)
        if not exists:
            continue
        if not filled(value) or looks_not_found(value):
            if path not in gap_fields:
                rep.error(f"{path} 为空或「未找到」，必须在 gaps 里登记（空着比编着强）")
            continue
        if path not in referenced and path not in gap_fields:
            rep.error(f"{path} 没有出处：provenance 里必须能回指轮次")


def scan_eval_words(obj, path: str, rep: Report) -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            scan_eval_words(value, f"{path}.{key}" if path else key, rep)
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            scan_eval_words(value, f"{path}[{i}]", rep)
    elif is_text(obj):
        for word in EVAL_WORDS:
            if word in obj:
                rep.warn(f"{path} 含评价词「{word}」：只抽取，不评价")
                break


def main(argv: list[str]) -> int:
    if len(argv) not in (3, 4):
        print(__doc__)
        return 2

    ledger = load(argv[1])
    chain = load(argv[2])
    prov = load(argv[3]) if len(argv) == 4 else None

    rep = Report()
    rounds_n = check_ledger(ledger, rep)
    check_chain(chain, rep)
    check_provenance(chain, prov, rounds_n, rep)
    scan_eval_words(chain, "", rep)

    print(f"账本：{argv[1]}")
    print(f"判断链：{argv[2]}")
    print(f"出处：{argv[3] if prov is not None else '（未提供）'}\n")
    rep.dump()
    return 1 if rep.errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
