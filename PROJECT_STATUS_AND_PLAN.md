# Daily Arxiv 项目现状与优化计划

## 已完成内容（当前可用）
- 每日抓取 `astro-ph.SR` 的当日 `new` 页面条目。
- 抓取范围包含：
  - `New submissions`
  - `Cross submissions`
  - 排除 `Replacement submissions`
- 已接入 Notion 数据库写入（upsert，按 `ArxivID` 去重）。
- 每篇条目已写入：标题、作者、摘要、链接、1句推荐理由、兴趣分。
- 支持本地备份（`data/raw`, `data/processed`, `data/state`）。
- 支持从 Notion 读回反馈并更新偏好权重（周更脚本）。

## 当前痛点（你已明确指出）
1. 阅读前无法判断 `Quality`（高/低质量），导致反馈流程不自然。
2. 每日流程如果要求过多手动评估，会不如直接浏览 arXiv 高效。

## 本轮优化目标
- 将反馈机制拆成两阶段：
  - 阅读前（快速筛选）
  - 阅读后（深度评估）
- 让你每天只需完成最小动作，就能获得更好推荐。

## 优化方案（本轮实现）
1. 引入“阅读前”字段：
   - `OpenNow`：`现在点开` / `稍后` / `跳过`
2. 评分逻辑分层：
   - 基础分（模型/关键词/历史偏好）
   - 阅读前修正（`Relevance` + `OpenNow`）
   - 阅读后修正（`Quality` + `FollowAction`，可选）
3. `Quality` 不再是每日必填项。
4. 更新文档，明确日常操作：
   - 每天先打 `Relevance + OpenNow`
   - 真正读过后再补 `Quality + FollowAction`

## 后续建议（下一阶段）
- 增加 “Must Read / Maybe / Skip” 三栏视图自动分组。
- 增加 “未读优先” 排序（高分且 `OpenNow=现在点开` 置顶）。
- 增加每周自动摘要：
  - 本周高相关论文
  - 你标记“持续关注”的新作者/机构变化

