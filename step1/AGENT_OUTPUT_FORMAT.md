# Agent 输出格式说明

这份文档只描述给 Agent 直接消费的数据结构（当前生产版本）。

## 1. 主入口文件

每天运行后会生成：

- `reports/latest.json`（推荐读取）
- `reports/{YYYY-MM-DD}.json`

这两个文件结构一致，都是 Agent 主入口。

## 2. 设计目标

- 主日报只保留热度前 100 条（最多 100 条）
- 每条可“点击”进入单篇 dossier
- 即使不能点击，也能在主日报直接读到全文

## 3. 主日报结构（关键字段）

```json
{
  "run_id": "run_20260310_040000",
  "generated_at": "2026-03-10T04:15:32.123456",
  "agent_feed_schema": "v2_top100_inline_full_text",
  "max_items": 100,
  "selected_count": 87,
  "statistics": {
    "total_articles": 87,
    "total_articles_all": 214,
    "clusters_count": 22,
    "representative_count": 22,
    "sources": ["cls", "sina", "yicai"],
    "categories": ["CN_WEB"]
  },
  "agent_feed": [
    {
      "article_id": 123,
      "title": "标题",
      "summary": "摘要",
      "full_text": "正文全文（兜底）",
      "source": "cls",
      "category": "CN_WEB",
      "cluster_id": "CN_WEB-3",
      "importance_score": 86.5,
      "url": "https://...",
      "publish_time": "2026-03-10T03:18:00",
      "dossier_path": "reports/articles/2026-03-10/article_123.json"
    }
  ],
  "top_articles": [123, 135, 118],
  "all_article_ids": [123, 135, 118]
}
```

## 4. 字段语义

### 顶层字段

- `agent_feed_schema`: 当前版本标识，固定为 `v2_top100_inline_full_text`
- `max_items`: 最大条数，固定 `100`
- `selected_count`: 本次实际入选数量
- `statistics.total_articles`: 入选日报的条数（<=100）
- `statistics.total_articles_all`: 流水线处理的全量文章数（可能 >100）

### `agent_feed[]`（Agent 主要读取）

- `article_id`: 文章唯一 ID
- `title`: 标题（中文优先）
- `summary`: 摘要（分析文本）
- `full_text`: 正文全文兜底
- `source`: 来源
- `category`: 分类
- `cluster_id`: 聚类 ID
- `importance_score`: 热度/重要性分
- `url`: 原始链接
- `publish_time`: 发布时间（ISO 字符串）
- `dossier_path`: 单篇 dossier 的本地路径

## 5. 推荐读取策略（Agent）

按下面顺序读取最稳妥：

1. 读 `reports/latest.json`
2. 遍历 `agent_feed`
3. 对每篇文章：
   - 先尝试读 `dossier_path`
   - 若读取失败或不可访问，直接使用同条里的 `full_text`

也就是：

- 有点读能力：优先 dossier
- 无点读能力：直接用主日报内联全文

## 6. 单篇 dossier 文件位置

每篇文章对应一个 dossier 文件：

- `reports/articles/{YYYY-MM-DD}/article_{article_id}.json`

例如：

- `reports/articles/2026-03-10/article_123.json`

## 7. 单篇 dossier 最小必需字段

每篇 dossier 至少包含：

- `article_id`
- `date`
- `title`
- `summary`
- `full_text`
- `source`
- `category`
- `tags`
- `related_articles`
- `url`
- `publish_time`

## 8. 快速自检

运行：

```bash
python scripts/verify_structured_data.py
```

检查点：

- `agent_feed` 条数不超过 100
- `agent_feed` 含 `dossier_path` 和 `full_text`
- dossier 必需字段齐全
