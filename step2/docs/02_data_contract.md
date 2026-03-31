# 02 Data Contract

## 1. Input Contract (Whitelist)

Accepted input paths only:

- `reports/final/latest.md`
- `reports/final/document-YYYYMMDDTHHMMSS.md`
- `reports/final/document-{run_id}.md`
- `reports/final/YYYY-MM-DD.md`
- `reports/latest.json`
- `reports/YYYY/MM/DD/latest.json`
- `reports/YYYY/MM/DD/result-{run_id}.json`
- `reports/YYYY/MM/DD/articles/YYYY-MM-DD/article_{id}.json`

Markdown input requirement (`reports/final/*.md`):

- Human-readable markdown body
- Trailing machine-readable JSON fenced block: ```json ... ```
- The JSON block must contain `agent_feed[]`

Top-level expected fields:

- `date`: string (`YYYY-MM-DD`)
- `generated_at`: string (ISO datetime)
- `agent_feed`: array of news items

Each `agent_feed` item minimum fields:

- `article_id`: string
- `title`: string
- `summary`: string
- `full_text`: string
- `source`: string
- `category`: string
- `cluster_id`: string
- `importance_score`: number
- `url`: string
- `publish_time`: string
- `dossier_path`: string (optional but recommended)
- `related_articles`: array (optional)

## 2. Dossier Contract

`dossier_path` points to per-article JSON file.

Minimum accepted dossier fields:

- `article_id`
- `full_text` or `content`

Optional helpful fields:

- `facts`
- `entities`
- `timeline`
- `related_articles`
- `source_meta`

## 3. Internal Object: `NewsRecord`

```python
NewsRecord(
    article_id: str,
    title: str,
    summary: str,
    full_text: str,
    source: str,
    category: str,
    cluster_id: str,
    importance_score: float,
    url: str,
    publish_time: str,
    dossier: dict | None,
    related_articles: list[dict],
)
```

## 4. Normalized Object: `NormalizedNews`

```python
NormalizedNews(
    record: NewsRecord,
    analysis_input_text: str,
    normalized_related: list[str],
)
```

## 5. Output Contracts

### 5.1 Agent A (`hot_analysis.schema.json`)

- `article_id`
- `is_hot_topic`
- `hot_score`
- `core_judgment`
- `why_hot[]`
- `impact_chain[]`
- `market_implications.short_term`
- `market_implications.mid_term`
- `market_implications.long_term`
- `counter_risks[]`
- `confidence`

### 5.2 Agent B (`novelty_analysis.schema.json`)

- `article_id`
- `novelty_score`
- `anomaly_score`
- `innovation_score`
- `core_novelty`
- `what_is_unusual[]`
- `broken_prior_beliefs[]`
- `historical_comparison`
- `false_alarm_risks[]`
- `confidence`

### 5.3 Debate critique (`critique.schema.json`)

- `article_id`
- `missing_points[]`
- `weak_evidence[]`
- `over_claims[]`

### 5.4 Debate patch (`revision_patch.schema.json`)

- `article_id`
- `patches[]`
- `updated_confidence`

### 5.5 Final report (`final_report.schema.json`)

- `date`
- `headline`
- `summary`
- `body_markdown`
- `key_consensus[]`
- `key_disagreements[]`

## 6. Source Priority Rules

1. `reports/latest.json`
2. latest available `reports/YYYY/MM/DD/latest.json`
3. `reports/final/latest.md` JSON block
4. latest available `reports/final/document-*.md` or `reports/final/YYYY-MM-DD.md`

5. If `dossier_path` exists and readable, use dossier content first.
6. Else use `full_text` from structured input item.
7. If both missing or blank, mark item as skipped with reason `empty_content`.
