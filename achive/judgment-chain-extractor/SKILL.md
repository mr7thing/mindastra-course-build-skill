---
name: judgment-chain-extractor
description: |
  从 AI 对话或绘图 agent 会话中提炼判断力、思考与证据链：先由人写下原始意图，再逐轮记录
  「人类提出什么 / AI 回应什么 / 人的判断表达在什么地方」，最后产出可直接提交到 Mindastra
  平台的判断链（thinking + ai_collab + 可选领域字段）。Use when a learner or mentor needs to turn
  an AI conversation transcript, a Claude Code / agent session, or an image-generation iteration
  history into structured judgment evidence; trigger on 提炼判断链、整理 AI 对话、把对话变成提交、
  证据链、思考证据、AI 协作裁决、逐轮记录、对话整理成字段. NOT for course package creation
  (that is goal-oriented-pbl-course) and NOT for courseware (interactive-courseware).
---

# Judgment Chain Extractor

一句话：**AI 只做抽取，不做润色；判断必须是人自己的。**

把一段人机协作的原始过程，变成两样东西：**轮次账本**（过程与出处）与**判断链**（可提交的结构化证据）。

## 0. 它解决什么

现有做法是把整段对话**一次性压成五项字段**。压扁之后三样东西没了：

1. **轮次结构**——不知道哪一轮发生了什么；
2. **出处**——不知道哪句是人的判断、哪句是 AI 的转述；
3. **顺序**——思考的形状在顺序里，重排之后就没了。

本技能保留这三样，并让产物**能直接发上平台**。

## 1. 何时用 / 不用

- 用：把 AI 对话、agent 会话、绘图迭代历史整理成判断链，准备提交到平台。
- 不用：建课（`goal-oriented-pbl-course`）、做课件（`interactive-courseware`）、与导师共研课程（`course-coauthor`）。

## 2. 输入

- 原始会话记录（文本对话 / agent transcript / 绘图会话的 prompt 与产出）。
- **人先写的原始意图声明**（见第 3 步，必须在提炼之前写）。

## 3. 四步流程（不许跳步）

**第一步：人先写意图（不看 AI）**
先凭记忆写下：这次我到底要解决什么、我最后选了什么、为什么。
**必须在让 AI 整理之前做**——否则会被它的总结带走。这一条是硬纪律，不是建议。

**第二步：逐轮账本**
按原始顺序逐轮记录，不合并、不重排、不补写没发生的轮次。格式见 [references/round-ledger.md](references/round-ledger.md)。
绘图会话的差异见 [references/modality-image.md](references/modality-image.md)。

**第三步：判断链**
从账本里抽出结构化判断链，格式与平台约束见 [references/judgment-chain.md](references/judgment-chain.md)。
每条字段必须能回指到账本里的轮次；**出处写进 sidecar，不写进提交载荷**（平台对 `thinking` 与 `ai_collab` 都是 `extra="forbid"`，多一个键就 422）。

**第四步：自检 + 确定性校验**
先自己核对（每条是不是我的话 / AI 转述有没有标 / `verify` 有没有外部锚 / 有没有「未找到」），再跑：

```bash
python3 achive/judgment-chain-extractor/scripts/validate_chain.py \
  <round-ledger.json> <judgment-chain.json> <provenance.json>
```

可直接跑黄金样本自检：`examples/` 下三个文件（账本 / 判断链 / 出处）应得 0 error。

退出码 0 = 可提交；1 = 有 ERROR 必须修；2 = 用法/IO 错误。校验是**确定性**的：没有 LLM、没有阈值、没有概率判定。

## 4. 硬规则（红线）

1. **只抽取，不改写、不润色、不补充**。抽不到就写「未找到」，不要猜。
2. **不许出现评价词**（很好 / 不错 / 有潜力 / 优秀）。
3. **人的判断必须标原文出处**；不是人说的，标「AI 转述」。
4. **不许让 AI 替你写判断**。它整理，你裁决。
5. **不许把「未找到」改成编的内容**。空着比编着强。
6. **不许隐藏你改过 AI 的地方**。改了哪里、为什么改，本身就是数据。
7. **`verify` 必须有外部锚**（问真人 / 查数据 / 实测 / 找反例）——"又问了一遍 AI"不算。
8. **E 的 `prediction`（预判 AI 会在哪错）与 C 的 `prediction`（预判现实）不许合并**。
9. **轮次不可合并、不可重排**。

## 5. 输出

| 文件 | 用途 | 是否提交到平台 |
| --- | --- | --- |
| `round-ledger.json` | 轮次账本（过程与出处） | 否（本地留档，可作附件/笔记） |
| `judgment-chain.json` | 判断链（`deliverable_content` / `thinking` / `ai_collab` / `fields`） | 是 |
| `provenance.json` | 字段 → 轮次出处的映射 | 否（sidecar） |

## 6. 发到平台

见 [references/platform-submission.md](references/platform-submission.md)。要点：规格先行（读规格 → 按规格产出 → 提交）、提交不可变、**先查后提交**、额度有限、草稿不占额度。

## 7. 与其他技能的关系

- 复用 `achive/course-coauthor/references/ai-collaboration.md` 的五项语义与三档外部锚。
- 复用 `achive/course-coauthor/references/ddr-fields.md` 的 A/B/C/D 字段原语与平台字段约束。
- **升级** `achive/course-coauthor/assets/public-notes/ai-record-to-fields.md`：从"一次性五项"扩到"逐轮账本 + 判断链 + 出处"。给学员的手填版见 [assets/public-note.md](assets/public-note.md)。
