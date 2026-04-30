# 仟流 (qianliu) · 个人知识操作系统

> 一个 Claude Code Skill，给你一套**通用骨架**，让你从零开始建自己的"第二大脑"。
>
> 灵感来源：[Andrej Karpathy](https://x.com/karpathy) 关于"未来每个人都应该有一个 LLM 维护的个人 wiki"的设想。**仟流 = 这个设想的可执行实现**。

---

## 它是什么

每天我们读文章、听播客、看视频、和 AI 聊天——大量信息过手即忘。下次再用，AI 不知道你看过什么、判断过什么、想清楚过什么。每次对话都是从零开始。

**仟流（qianliu）** 给你一套最小可行的"个人知识沉淀系统"：

- **4 层目录架构**（Inbox → Wiki → Output → Agents）
- **3 大核心操作**（Ingest 摄入 / Query 查询 / Lint 自检）
- **2 个核心 Prompt**（知识提取器 + 健康自检器）

跑通这套流程后，每读一篇文章、每和 AI 想通一个问题，都会沉淀进你的知识库，可以被反复复用。

---

## 它**不是**什么

为了保持轻量、通用、隐私安全，这个 skill **刻意不包含**：

- ❌ 自动化定时抽取（cron / launchd）—— 用户环境差异大，自己配
- ❌ 录音/语音抽取功能 —— 需要绑定具体 API，不通用
- ❌ "数字人格卡"等高级模块 —— 那是更进阶的玩法
- ❌ 任何示例的"个人内容" —— 知识库必须由你自己生长

如果你想要这些高级功能，参考 [skill-jiage](https://github.com/Stephen66000/skill-jiage)（仟流出品的扩展模块）。

---

## 快速开始

### 安装

把这个目录放到 `~/.claude/skills/qianliu/`（如果你已经把 skill-jiage 整体克隆，已经在了）。

### 第一次使用

在 Claude Code 里说：

```
建仟流
```

或者：

```
qianliu init
```

Claude 会问你想建在哪个目录，然后从 `templates/` 复制四层结构过去。

### 摄入第一篇素材

把任意 PDF / 长文 / 文章链接 / 对话片段丢给 Claude，说：

```
摄入这个 → /path/to/article.pdf
```

或者：

```
ingest 这段对话
```

Claude 会调用 `extractor.md` prompt，把素材**原子化**拆解成多个独立的概念页面，写进 `2_Brain_Wiki/`。

### 查询知识

```
我的仟流里有关于 X 的笔记吗
```

或：

```
关于"成瘾机制"我之前写过什么
```

Claude 会先读 `index.md`，定向找到相关页面，综合回答。

### 定期自检（推荐每 1-2 周一次）

```
仟流自检
```

Claude 会调用 `health-checker.md`，全局扫描你的知识库，输出诊断报告：
- 重复内容
- 矛盾观点
- 断头链接（被引用但未创建的概念）
- 孤儿页面（没被任何文件引用过）
- 随机漫步（创作灵感）

---

## 四层架构详解

```
qianliu/  (或你喜欢的任何名字)
├── 1_Inbox_Raw/        ← 原始素材（只读，AI 不修改）
├── 2_Brain_Wiki/       ← LLM 维护的知识库（核心）
├── 3_Output_Channels/  ← 输出渠道（你的写作/视频/课件）
└── 4_Agents_System/    ← 工作流和 prompt
```

**为什么是这四层？**

- **Inbox** vs **Wiki** 分离：原始素材只读，避免 AI 误改
- **Wiki** vs **Output**：知识库无限累加，输出按任务驱动
- **Agents** 单独一层：操作规程集中，方便迭代

> `2_Brain_Wiki/` 这个结构名保留 "Wiki" 一词，是因为 Karpathy 用 "LLM Wiki" 命名了这种"原子化+双向链接"的个人知识库形态。仟流是这个 Wiki 模式的一种实现。

---

## 设计哲学

> "AI 负责写和维护知识库，你负责提供原料、提问、决策。"

不是一个"AI 替你思考"的工具，是"你和 AI 共同思考"的脚手架。

- ✅ 原子化（一个概念=一个文件）
- ✅ 双向链接（用 `[[ ]]` 编织网络）
- ✅ 索引优先（永远先读 index.md，不要全文扫描）
- ✅ 不绑定工具（只用 markdown，跨编辑器/AI 可移植）

---

## 文件结构

```
qianliu/
├── skill.md                                  # Claude 加载的主入口
├── README.md                                 # 你正在读的这个
├── templates/                                # 用户初始化时拷贝的模板
│   ├── 1_Inbox_Raw/
│   │   └── .gitkeep
│   ├── 2_Brain_Wiki/
│   │   ├── index.md                          # 主索引模板
│   │   └── log.md                            # 操作日志模板
│   ├── 3_Output_Channels/
│   │   └── .gitkeep
│   └── 4_Agents_System/
│       └── prompts/
│           ├── extractor.md                  # 知识提取器
│           └── health-checker.md             # 健康自检器
└── docs/
    └── architecture.md                       # 架构详解（可选阅读）
```

---

## 命名说明

- **仟流 / qianliu**：这个 skill 的产品名（出品方：[仟流科技](https://github.com/Stephen66000)）
- **LLM Wiki**：Karpathy 提出的方法论概念，仟流是它的一种实现
- **Brain Wiki / `2_Brain_Wiki/`**：四层架构里的结构名，沿用"个人 wiki"传统

---

## 进阶玩法（V2 路线图）

V1 故意保持轻量。如果 V1 用户反馈好，V2 会考虑加：

- 周期性自动 lint（cron 每周一跑健康自检）
- 与录音/笔记 API 的集成（getnote/Notion/Obsidian）
- 数字人格卡（基于知识库沉淀生成创作风格档案）
- 跨设备同步（Git/iCloud/Dropbox 推荐配置）

---

## 致谢

- **Andrej Karpathy** — 提出"个人 LLM Wiki"概念
- **Obsidian 社区** — 双向链接 + 原子化笔记的实践传统
- **早期用户** — 反馈让仟流越来越好

---

## License

MIT。Fork、改造、卖钱都可以——希望它真的帮到人。
