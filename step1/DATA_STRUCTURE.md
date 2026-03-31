# 数据结构说明文档

本文档详细说明新闻早餐系统的**结构化输出数据**，为后续的 Agent 工作流、深度分析、自动化处理提供标准化的数据接口。

---

## 一、输出文件结构

每次运行后，系统会生成以下文件：

```
reports/
├── 2026-03-10.html              # 人类可读的HTML报告
├── latest.html                  # 最新HTML报告（符号链接）
│
├── 2026-03-10.json              # 结构化日报JSON（仅前100热度）
├── latest.json                  # 最新日报JSON（仅前100热度）
│
└── articles/                    # 文章 dossier 目录
    └── 2026-03-10/              # 按日期分目录
        ├── article_123.json     # 单篇文章完整档案
        ├── article_124.json
        ├── article_125.json
        └── ...
```

### 存储路径规则

- **HTML 报告**: `reports/{YYYY-MM-DD}.html` 和 `reports/latest.html`
- **日报 JSON**: `reports/{YYYY-MM-DD}.json` 和 `reports/latest.json`
- **文章 Dossiers**: `reports/articles/{YYYY-MM-DD}/article_{document_id}.json`

---

## 二、日报 JSON 结构 (`daily_report.json`)

### 完整示例

```json
{
  "run_id": "run_20260310_040000",
  "generated_at": "2026-03-10T04:15:32.123456",
  "metadata": {
    "pipeline": {
      "translate_enabled": true,
      "cluster_enabled": true,
      "importance_enabled": true,
      "summary_enabled": true,
      "sentiment_enabled": true
    },
    "window": {
      "start": "2026-03-09T04:00:00",
      "end": "2026-03-10T04:00:00"
    }
  },
  "statistics": {
    "total_articles": 45,
    "total_articles_all": 126,
    "clusters_count": 12,
    "representative_count": 12,
    "sources": ["财联社", "新浪财经", "第一财经", "华尔街见闻"],
    "categories": ["CN_WEB", "INTL_WEB"]
  },
  "max_items": 100,
  "selected_count": 45,
  "clusters": [
    {
      "cluster_id": "CN_WEB-0",
      "member_count": 5,
      "representative_article_id": 123,
      "articles": [123, 127, 131, 135, 142]
    }
  ],
  "agent_feed": [
    {
      "article_id": 123,
      "title": "美联储宣布维持利率不变，市场反应平淡",
      "summary": "...",
      "full_text": "...完整正文（点击失败时可直接读）...",
      "source": "华尔街见闻",
      "category": "INTL_WEB",
      "cluster_id": "INTL_WEB-3",
      "importance_score": 78.5,
      "url": "https://...",
      "publish_time": "2026-03-09T18:30:00",
      "dossier_path": "reports/articles/2026-03-10/article_123.json"
    }
  ],
  "top_articles": [123, 125, 127, 130, 132],
  "all_article_ids": [123, 125, 127, ...]
}
```

### 字段说明

| 字段 | 类型 | 说明 |
|------|------|------|
| `run_id` | string | 本次运行的唯一标识 |
| `generated_at` | string (ISO 8601) | 生成时间 |
| `metadata.pipeline` | object | 启用的流水线阶段 |
| `metadata.window` | object | 数据时间窗口 |
| `statistics` | object | 统计摘要 |
| `statistics.total_articles` | int | 入选日报的文章数（最多100） |
| `statistics.total_articles_all` | int | 本次流水线处理的全量文章数 |
| `statistics.clusters_count` | int | 簇的数量 |
| `statistics.representative_count` | int | 代表性文章数量 |
| `statistics.sources` | array | 数据来源列表 |
| `statistics.categories` | array | 文章分类列表 |
| `clusters` | array | 簇信息列表 |
| `clusters[].cluster_id` | string | 簇ID |
| `clusters[].member_count` | int | 成员数量 |
| `clusters[].representative_article_id` | int | 代表文章ID |
| `clusters[].articles` | array | 成员文章ID列表 |
| `max_items` | int | 日报最大条数（固定100） |
| `selected_count` | int | 当前日报实际条数 |
| `agent_feed` | array | Agent直接消费的数据列表（含全文兜底） |
| `agent_feed[].dossier_path` | string | 单篇 dossier 的本地路径（可点击读取） |
| `agent_feed[].full_text` | string | 主日报内联全文（点击失败时直接读） |
| `top_articles` | array | 按重要性排序的入选文章ID |
| `all_article_ids` | array | 入选日报的文章ID列表 |

---

## 三、文章 Dossier 结构 (`article_*.json`)

### 完整示例

```json
{
  "article_id": 123,
  "date": "2026-03-09T18:30:00",
  "title": "美联储宣布维持利率不变，市场反应平淡",
  "title_original": "Fed Holds Rates Steady",
  "summary": "美联储在本周的议息会议上维持基准利率不变，符合市场预期。会后声明强调劳动力市场的稳健性和通胀的持续降温...",
  "full_text": "【华盛顿3月9日电】美联储联邦公开市场委员会（FOMC）周三结束为期两天的议息会议...",
  "full_text_original": "WASHINGTON, March 9 - The Federal Reserve held interest rates steady...",
  "body_preview": "美联储联邦公开市场委员会（FOMC）周三结束为期两天的议息会议，宣布维持联邦基金利率目标区间在5.25%-5.50%...",
  "source": "华尔街见闻",
  "source_doc_id": "wsj_20260309_183022",
  "url": "https://wallstreetcn.com/articles/3712345",
  "publish_time": "2026-03-09T18:30:00",
  "fetch_time": "2026-03-09T19:15:22",
  "category": "INTL_WEB",
  "language": "en",
  "tags": [
    "INTL_WEB",
    "华尔街见闻",
    "representative",
    "cluster:INTL_WEB-3"
  ],
  "cluster_id": "INTL_WEB-3",
  "is_representative": true,
  "related_articles": [
    {
      "article_id": 127,
      "title": "金融市场对美联储决定反应平淡，美股微涨",
      "similarity": 0.89
    },
    {
      "article_id": 131,
      "title": "分析师：美联储年内或有两次降息机会",
      "similarity": 0.85
    }
  ],
  "importance_score": 78.5,
  "sentiment_score": 52.3,
  "storage_mode": "permanent",
  "raw_object_key": "raw/2026/03/09/wsj_20260309_183022.html",
  "normalized_text_hash": "a3f5e8d9c2b1..."
}
```

### 字段说明

#### 基础标识

| 字段 | 类型 | 说明 |
|------|------|------|
| `article_id` | int | 文章唯一标识（数据库ID） |
| `date` | string (ISO 8601) | 文章日期（优先使用发布时间） |

#### 标题和摘要

| 字段 | 类型 | 说明 |
|------|------|------|
| `title` | string | 标题（中文优先） |
| `title_original` | string | 原始标题 |
| `summary` | string | 分析摘要/提炼文本 |

#### 正文内容

| 字段 | 类型 | 说明 |
|------|------|------|
| `full_text` | string | 完整正文（中文优先） |
| `full_text_original` | string | 原始语言正文 |
| `body_preview` | string | 正文预览（前500字符） |

#### 来源信息

| 字段 | 类型 | 说明 |
|------|------|------|
| `source` | string | 数据源名称 |
| `source_doc_id` | string | 源站文档ID |
| `url` | string | 原始网页地址 |
| `publish_time` | string (ISO 8601) | 发布时间 |
| `fetch_time` | string (ISO 8601) | 抓取时间 |

#### 分类和标签

| 字段 | 类型 | 说明 |
|------|------|------|
| `category` | string | 文章分类（CN_WEB/INTL_WEB/MAIL_SUBS） |
| `language` | string | 语言代码（zh-cn/en/etc） |
| `tags` | array | 标签列表（来源、分类、簇等） |

#### 聚类和关联

| 字段 | 类型 | 说明 |
|------|------|------|
| `cluster_id` | string | 所属簇ID |
| `is_representative` | boolean | 是否为簇代表文章 |
| `related_articles` | array | 相关文章列表（同簇成员） |
| `related_articles[].article_id` | int | 相关文章ID |
| `related_articles[].title` | string | 相关文章标题 |
| `related_articles[].similarity` | float | 相似度分数 |

#### 分析评分

| 字段 | 类型 | 说明 |
|------|------|------|
| `importance_score` | float | 重要性评分（0-100） |
| `sentiment_score` | float | 情感分数（0-100，50为中性） |

#### 存储信息

| 字段 | 类型 | 说明 |
|------|------|------|
| `storage_mode` | string | 存储模式（permanent/temporary/expired） |
| `raw_object_key` | string | COS对象存储键 |
| `normalized_text_hash` | string | 正文哈希（用于去重） |

---

## 四、使用示例

### 1. 读取日报概览

```python
import json
from pathlib import Path

# 读取最新日报
report_path = Path("reports/latest.json")
with report_path.open("r", encoding="utf-8") as f:
    daily_report = json.load(f)

print(f"总文章数: {daily_report['statistics']['total_articles']}")
print(f"聚类数: {daily_report['statistics']['clusters_count']}")
print(f"数据来源: {', '.join(daily_report['statistics']['sources'])}")
```

### 2. 读取单篇文章完整档案

```python
import json
from pathlib import Path

# 读取特定文章
article_id = 123
date_key = "2026-03-10"
article_path = Path(f"reports/articles/{date_key}/article_{article_id}.json")

with article_path.open("r", encoding="utf-8") as f:
    dossier = json.load(f)

print(f"标题: {dossier['title']}")
print(f"摘要: {dossier['summary']}")
print(f"重要性: {dossier['importance_score']}")
print(f"相关文章: {len(dossier['related_articles'])} 篇")
```

### 3. 批量读取所有 Dossiers

```python
import json
from pathlib import Path

date_key = "2026-03-10"
articles_dir = Path(f"reports/articles/{date_key}")

all_dossiers = []
for dossier_file in articles_dir.glob("article_*.json"):
    with dossier_file.open("r", encoding="utf-8") as f:
        all_dossiers.append(json.load(f))

# 按重要性排序
all_dossiers.sort(key=lambda x: x['importance_score'], reverse=True)

# 打印 Top 10
for i, d in enumerate(all_dossiers[:10], 1):
    print(f"{i}. [{d['importance_score']:.1f}] {d['title']}")
```

### 4. 分析簇关系

```python
import json
from pathlib import Path
from collections import defaultdict

# 读取日报
with Path("reports/latest.json").open("r", encoding="utf-8") as f:
    daily_report = json.load(f)

# 构建簇索引
cluster_index = defaultdict(list)
for cluster in daily_report['clusters']:
    cluster_id = cluster['cluster_id']
    for article_id in cluster['articles']:
        cluster_index[cluster_id].append(article_id)

# 查找某篇文章的所有相关文章
target_article_id = 123
for cluster_id, members in cluster_index.items():
    if target_article_id in members:
        print(f"文章 {target_article_id} 属于簇 {cluster_id}")
        print(f"该簇共有 {len(members)} 篇文章: {members}")
        break
```

### 5. 为 Agent 准备输入

```python
import json
from pathlib import Path

def prepare_agent_input(article_id: int, date_key: str) -> dict:
    """
    为 Agent 工作流准备标准化输入
    """
    # 读取 dossier
    article_path = Path(f"reports/articles/{date_key}/article_{article_id}.json")
    with article_path.open("r", encoding="utf-8") as f:
        dossier = json.load(f)
    
    # 读取相关文章的 dossiers
    related_dossiers = []
    for rel in dossier.get('related_articles', []):
        rel_path = Path(f"reports/articles/{date_key}/article_{rel['article_id']}.json")
        if rel_path.exists():
            with rel_path.open("r", encoding="utf-8") as f:
                related_dossiers.append(json.load(f))
    
    # 构建 Agent 输入
    agent_input = {
        "target_article": {
            "title": dossier['title'],
            "summary": dossier['summary'],
            "full_text": dossier['full_text'],
            "metadata": {
                "source": dossier['source'],
                "date": dossier['date'],
                "importance": dossier['importance_score'],
                "sentiment": dossier['sentiment_score'],
            }
        },
        "context_articles": [
            {
                "title": rd['title'],
                "summary": rd['summary'],
                "similarity": next(
                    (r['similarity'] for r in dossier['related_articles'] 
                     if r['article_id'] == rd['article_id']), 
                    0.0
                )
            }
            for rd in related_dossiers
        ],
        "cluster_info": {
            "cluster_id": dossier['cluster_id'],
            "is_representative": dossier['is_representative'],
            "total_members": len(dossier['related_articles']) + 1
        }
    }
    
    return agent_input

# 使用示例
agent_input = prepare_agent_input(article_id=123, date_key="2026-03-10")
print(json.dumps(agent_input, ensure_ascii=False, indent=2))
```

---

## 五、数据更新频率

| 文件类型 | 更新时机 | 保留策略 |
|---------|---------|---------|
| HTML 报告 | 每次运行后 | 永久保留 |
| 日报 JSON | 每次运行后 | 永久保留 |
| 文章 Dossiers | 每次运行后 | 永久保留（representative），定期清理（temporary） |

---

## 六、数据质量保证

### 必需字段检查

以下字段始终存在（即使为空字符串）：

- `article_id` - 不会为空
- `title` - 至少有原始标题
- `source` - 至少为 "unknown"
- `category` - 至少为空字符串
- `full_text` - 至少有原始正文或预览
- `importance_score` - 默认 0.0
- `sentiment_score` - 默认 50.0

### 可选字段

以下字段可能为空：

- `summary` - 如果摘要阶段被禁用
- `related_articles` - 如果聚类被禁用或文章未分簇
- `url` - 邮件订阅等来源可能无URL
- `publish_time` - 某些来源可能缺失

---

## 七、与数据库的关系

**Dossier JSON 是数据库的完整快照**：

- `article_id` 对应 `documents.id`
- JSON 包含 `documents` 表和 `document_bodies` 表的联合数据
- JSON 文件可独立使用，无需访问数据库
- 数据库用于增量更新和查询，JSON 用于批处理和 Agent 工作流

---

## 八、后续扩展建议

### 为 A/B/C Agent 工作流准备

1. **Agent A（热点深评）**：
   - 输入：`importance_score` >= 75 的 dossiers
   - 关注：`cluster_id`, `related_articles`, `tags`

2. **Agent B（新颖/反常深评）**：
   - 输入：`sentiment_score` 异常（< 30 或 > 70）的 dossiers
   - 关注：`full_text`, `source`, `publish_time`

3. **Agent C（综合定稿）**：
   - 输入：A/B 的输出 + 原始 dossiers
   - 输出：最终 2000 字分析报告

### 增加 Evaluation 支持

可在 dossier 中增加以下字段（用于后续 eval）：

```json
{
  "evaluation": {
    "human_score": null,
    "agent_a_output": "",
    "agent_b_output": "",
    "agent_c_output": "",
    "final_report": "",
    "eval_metrics": {
      "抓住主线": null,
      "信息增量": null,
      "证据链": null,
      "角色定位": null
    }
  }
}
```

---

## 九、版本历史

| 版本 | 日期 | 变更说明 |
|------|------|---------|
| 1.0 | 2026-03-10 | 初始版本，支持基础 dossier 字段和日报 JSON |

---

## 附录：完整字段清单

### Dossier 完整字段列表（45个字段）

```
article_id, date, title, title_original, summary,
full_text, full_text_original, body_preview,
source, source_doc_id, url, publish_time, fetch_time,
category, language, tags,
cluster_id, is_representative, related_articles,
importance_score, sentiment_score,
storage_mode, raw_object_key, normalized_text_hash
```

### 日报 JSON 完整字段列表

```
run_id, generated_at, metadata, statistics, clusters, top_articles, all_article_ids
```

---

**文档维护者**: GitHub Copilot  
**最后更新**: 2026-03-10  
**联系方式**: 项目 Issues 或 PR
