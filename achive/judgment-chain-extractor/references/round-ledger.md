# 轮次账本（Round Ledger）

> 目的：保住**过程与出处**。判断链是结论，账本是证据——没有账本，判断链无法被核对。

## 1. 格式

```jsonc
{
  "session": {
    "source": "claude-code | chat | drawing-agent | 其他",
    "title": "这次会话在做什么",
    "started_at": "ISO 时间或 null"
  },
  // 第一步由人先写；提炼阶段不得改写它
  "declared_intent": {
    "text": "我这次到底要解决什么",
    "written_by": "human",
    "written_before_extraction": true
  },
  "rounds": [
    {
      "n": 1,
      "human_ask": "这一轮我向 AI 提了什么（尽量用原话）",
      "ai_response": "AI 回应了什么（要点；绘图会话写产出资产引用 + 描述）",
      "human_reaction": {
        "type": "adopt | modify | reject | ask_more | none",
        "note": "改了什么、为什么改；否掉的话否掉什么"
      },
      "judgment": {
        "present": true,
        "kind": "framing | tradeoff | evidence | verification | risk",
        "quote": "人的判断原文（必须是本轮 human_ask 或 human_reaction.note 的子串）"
      },
      "evidence_anchor": "外部锚：谁说的 / 哪份资料 / 哪次实测；没有就 null"
    }
  ]
}
```

## 2. 规则

1. **序号从 1 开始、连续递增**。不可合并、不可重排、不可补写没发生的轮次。
2. **每轮必须有 `human_ask` 与 `ai_response`**。一轮里人没说话（AI 连续输出）也要记，`human_ask` 写「（本轮无人类输入）」。
3. **`judgment.present=true` 必须给 `quote`，且 `quote` 必须是本轮 `human_ask` 或 `human_reaction.note` 的子串**——校验脚本会做子串比对，这是防编造出处的关键。
4. **`human_reaction.type` 只允许五个值**。`modify` 必须写 `note`：改了什么、为什么。
5. **`evidence_anchor` 只写外部锚**。"我又问了一遍 AI" 不是锚，写 `null`。
6. **`declared_intent` 必须在提炼前由人写**。提炼阶段读到它就当作不可改的输入。

## 3. 怎么找"判断在哪一轮"

判断通常出现在三处：

- **修改指令里**："把檐口压薄一点" —— 这就是判断（`tradeoff`）。
- **否掉的地方**：`human_reaction.type=reject` 的 `note`。
- **追问的理由**：`ask_more` 时人说的"因为我不信这个数"。

不在"总结段"里。总结段往往是 AI 写的。
