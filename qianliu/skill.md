---
name: qianliu
description: 仟流 · 个人知识操作系统 — 基于 Karpathy LLM Wiki 模式，给你一套四层架构的目录骨架（Inbox → Wiki → Output → Agents），让 Claude 帮你做"摄入、查询、健康检查"三大操作，把零散信息编织成可复利的"第二大脑"。当用户说"建仟流"、"qianliu init"、"仟流知识库"、"建 LLM wiki"、"建知识库"、"个人知识系统"时触发。
---

# 仟流 · 个人知识操作系统（qianliu）

> 基于 [Andrej Karpathy 关于 LLM Wiki 的设想](https://x.com/karpathy)——"未来每个人都应该有一个由 LLM 维护的个人 wiki"——做出的可执行实现。
>
> 这个 skill 给你一套**通用的四层骨架**，让你从零开始建自己的"第二大脑"。**不打包任何个人内容**，所有"血肉"由你自己沉淀。

---

## 触发词

`建仟流` / `qianliu init` / `仟流知识库` / `建 LLM wiki` / `建个人知识库` / `个人知识 OS` / `karpathy wiki`

---

## 四层架构（核心心智模型）

```
你的项目根目录/qianliu/  (或 LLM_Knowledge_OS/，按你喜好命名)
├── 1_Inbox_Raw/        ← 原始素材（只读，AI 不修改）
│                          PDF、长文、对话记录、录音转写...统统先扔这里
│
├── 2_Brain_Wiki/       ← LLM 编织的知识库（AI 持续维护）
│                          原子化的概念页面、双向链接、按主题归档
│
├── 3_Output_Channels/  ← 输出渠道（你的写作/视频/课件等）
│                          从 Wiki 调用素材到这里产出
│
└── 4_Agents_System/    ← 工作流配置
                           prompts/ 装着 extractor / health-checker 等核心 Prompt
```

**为什么是这四层？**

- **Inbox** vs **Wiki** 分离：原始素材只读，避免 AI 误改你的笔记
- **Wiki** vs **Output**：知识沉淀和创作产出分开，Wiki 是无限累加的库，Output 是任务驱动的产物
- **Agents** 单独一层：操作规程和 prompt 集中放，方便迭代

> 注：目录里的"Wiki"是 Karpathy 提出的概念词（指"原子化+双向链接的个人知识库"），所以保留 `2_Brain_Wiki/` 这个结构名不变。"仟流/qianliu"是这个 skill 的产品名。

---

## 三大核心操作（用户主动调用）

### 1. Ingest（摄入新素材）

**触发词：** "摄入这个"、"把这篇文章加进仟流"、"ingest"

**流程：**
1. 用户提供新素材（PDF / 长文 / 对话 / URL）
2. 原文保存到 `1_Inbox_Raw/{date}-{topic}.md`
3. 用 `4_Agents_System/prompts/extractor.md` 做原子化提取
4. 生成多个独立的概念页面写入 `2_Brain_Wiki/{category}/`
5. 更新 `2_Brain_Wiki/index.md` 主索引
6. 追加 `2_Brain_Wiki/log.md` 操作日志

### 2. Query（查询知识）

**触发词：** "查仟流"、"我的仟流里说过什么"、"关于 X 的笔记"

**流程：**
1. 先读 `2_Brain_Wiki/index.md` 主索引找候选页面
2. 读取相关页面综合回答
3. 如果回答时产生了**新结论**，把这个结论写回知识库（"复利"机制）

### 3. Lint（健康检查）

**触发词：** "仟流自检"、"健康检查"、"清理仟流"

**流程：**
1. 全量扫描 `2_Brain_Wiki/`
2. 用 `4_Agents_System/prompts/health-checker.md` 做诊断
3. 输出报告：重复内容 / 矛盾观点 / 断头链接 / 孤儿页面
4. 让用户决定怎么改

---

## 初始化操作（首次使用）

当用户说"建仟流" / "qianliu init"时：

```bash
# 1. 确认安装位置（默认在用户给的项目根目录）
read -p "你想在哪个目录建知识库？(默认: ./qianliu): " TARGET
TARGET=${TARGET:-./qianliu}

# 2. 复制 skill 自带模板到目标目录
SKILL_DIR=~/.claude/skills/qianliu
cp -r "$SKILL_DIR/templates/" "$TARGET/"

# 3. 把 1_Inbox_Raw 和 3_Output_Channels 的 .gitkeep 替换为 README
# (templates 已带，跳过)

echo "✅ 仟流知识库已初始化在 $TARGET"
echo "下一步：把任意素材丢到 1_Inbox_Raw/，然后说'摄入这个'"
```

---

## 操作规程的关键约束

1. **不要污染 Inbox**：`1_Inbox_Raw/` 永远只读，AI 不应该修改其中文件
2. **Wiki 页面要原子化**：一个概念=一个 .md 文件，不要写长篇大论
3. **双向链接习惯**：在文件里提到其他概念时用 `[[概念名]]`，哪怕该文件还不存在
4. **每次 Ingest 后必须更新 index.md 和 log.md**：维护索引和操作日志是知识库健康的根基
5. **Lint 是定期操作**：建议用户每 1-2 周跑一次

---

## 配套 Prompt 文件（templates/4_Agents_System/prompts/）

- `extractor.md` — 知识提取器：把 Inbox 的长文拆解成原子化 Wiki 页面
- `health-checker.md` — 健康自检器：扫描知识库找重复/矛盾/断链

这两个 prompt 用户可以根据自己的领域改写（比如增加专业领域的提取规则）。

---

## 这个 skill **不做**什么

为了保持轻量、通用、隐私安全，**这个 skill 刻意不包含**：

- ❌ 自动定时抽取（cron / launchd）—— 各用户环境差异太大，自己配
- ❌ 录音/语音抽取功能 —— 需要绑定具体 API（如 get笔记），不通用
- ❌ "数字人格卡"等高级模块 —— 那是更进阶的玩法，先把基础跑通再说
- ❌ 任何示例的"个人内容" —— 知识库必须由你自己生长

**如果你想要这些高级功能，参考 [skill-jiage](https://github.com/Stephen66000/skill-jiage)** —— 仟流出品的扩展模块（含 soul-extractor + 数字人格更新等高级玩法）。

---

## 设计哲学

> "AI 负责写和维护知识库，你负责提供原料、提问、决策。"

这不是一个"AI 替你思考"的工具，是一个"你和 AI 共同思考"的脚手架。

Karpathy 那个推文的精髓：**未来知识工作的形态，是每个人都有一个 AI 维护的、属于自己的 wiki。** 仟流给你那个 wiki 的"骨架"——肉得你自己长。

---

## 命名说明

- **仟流 / qianliu**：这个 skill 的产品名（出品方：仟流科技）
- **LLM Wiki**：Karpathy 提出的方法论概念，仟流是这个概念的一种实现
- **Brain Wiki / `2_Brain_Wiki/`**：四层架构里的结构名，致敬"个人知识 wiki"传统
