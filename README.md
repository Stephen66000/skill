# 佳哥的 Claude Code Skills 合集

这里是我在用的 Claude Code Skills，觉得有用的可以直接拿去用。

---

## 包含的 Skills

### lijia-hkrr — HKR 内容评估

基于 HKR 框架对新媒体内容进行评分和诊断。

**触发方式：** 对话里说「hkr审核」即可启动

**HKR 框架：**
- **H（Happiness/Hook）** — 内容有没有趣味性？能不能 3 秒内抓住注意力？
- **K（Knowledge）** — 有没有干货？看完能不能学到东西？
- **R（Resonance）** — 有没有情绪共鸣？读者会不会想转发？
- **R（Rhythm）** — 节奏流不流畅？能不能引导读者看完？

**输出内容：**
- HKR 四维评分（1-10分）
- 亮点分析 + 缺失问题
- 具体优化建议
- 评级：S / A / B / C

---

## 安装方法

1. 下载这个仓库
2. 把 `lijia-hkrr` 文件夹复制到 `~/.claude/skills/` 目录下
3. 重启 Claude Code
4. 对话里说「hkr审核」，把你的内容发给它即可

```bash
# 复制到 skills 目录
cp -r lijia-hkrr ~/.claude/skills/
```

---

## 关于我

仟流科技 CEO，专注 AI 应用落地。

公众号：搜「李佳 Lijia」
