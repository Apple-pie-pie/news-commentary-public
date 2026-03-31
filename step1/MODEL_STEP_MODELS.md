# 模型使用清单（按流程步骤）

本文档列出当前程序每一步实际使用的模型型号（Model ID）、配置来源和回退逻辑。

## 当前实际模型型号（不是路径）
- 向量化（Embedding）: `Alibaba-NLP/gte-Qwen2-7B-instruct`
- 聚类 Rerank / 重要性: `BAAI/bge-reranker-v2-gemma`
- 摘要: `Qwen/Qwen2.5-72B-Instruct`
- 翻译: 默认 `facebook/nllb-200-distilled-600M`（可通过 `models.translation_path` 覆盖）
- 情感: 当前 `sentiment_path` 为空，未启用固定型号（走规则回退）

## 0. 数据源
- 步骤: `Fetch`
- 当前策略: 仅 `tushare`（已在程序中硬编码，仅保留 Tushare 分析链路）
- 使用模型: 无

## 1. 标准化
- 步骤: `NormalizeService`
- 使用模型: 无（规则清洗/字段规范化）

## 2. 翻译
- 步骤: `TranslateService -> TranslationRunner`
- 代码路径: `app/services/translate_service.py`, `app/models/translation_runner.py`
- 当前传入模型型号: `models.translation_path`（若未配置则默认 `facebook/nllb-200-distilled-600M`）
- 说明: 翻译 pipeline 使用 `transformers.pipeline("translation", model=...)`
- 推荐翻译型号: `facebook/nllb-200-distilled-600M`
- 回退逻辑: 模型不可用时返回原文（不阻塞主流程）

## 3. 向量化与聚类
- 步骤: `ClusterService -> BGEEmbedder`
- 代码路径: `app/services/cluster_service.py`, `app/models/bge_embedder.py`
- 主模型型号: `Alibaba-NLP/gte-Qwen2-7B-instruct`
- 相似度: 余弦相似度（cosine similarity）
- 阈值配置: `config/settings.yaml -> thresholds.*`
- 回退逻辑: 嵌入模型失败时，退化为哈希向量（保证流程可跑）

## 4. Rerank（聚类二阶段判定）
- 步骤: `ClusterService -> Reranker`
- 代码路径: `app/models/reranker.py`
- 主模型型号: `BAAI/bge-reranker-v2-gemma`
- 回退逻辑: 模型失败时使用 Jaccard 相似度

## 5. 重要性评分
- 步骤: `ImportanceService -> ImportanceRunner`
- 代码路径: `app/services/importance_service.py`, `app/models/importance_runner.py`
- 主模型型号: `BAAI/bge-reranker-v2-gemma`（CrossEncoder）
- 回退逻辑: 关键词规则打分（fallback keyword scorer）

## 6. 摘要
- 步骤: `SummaryService -> QwenRunner`
- 代码路径: `app/services/summary_service.py`, `app/models/qwen_runner.py`
- 主模型型号: `Qwen/Qwen2.5-72B-Instruct`
- 回退逻辑: 抽取式摘要（取句子前几句）

## 7. 情感
- 步骤: `SentimentService -> SentimentRunner`
- 代码路径: `app/services/sentiment_service.py`, `app/models/sentiment_runner.py`
- 模型来源: `secrets.yaml -> models.sentiment_path`
- 当前配置现状: `sentiment_path` 为空字符串（通常会走回退规则）
- 可选推荐型号:
  - `cardiffnlp/twitter-xlm-roberta-base-sentiment`
  - `IDEA-CCNL/Erlangshen-Roberta-110M-Sentiment`
- 输出定义:
  - `sentiment_value` 范围 `[-1, 1]`（负面到正面）
  - `sentiment_score = sentiment_value * SENTIMENT_COEFFICIENT * cluster_size`
- 回退逻辑: 词典规则（正负词计数）

## 8. 排序与保留
- 步骤: `RankingService`, `RetentionService`
- 使用模型: 无（规则排序与保留策略）

## 9. 输出
- 人机可读文档: `reports/latest.md`
- 机器可读结构化: `reports/latest.json`
- 说明: 输出中仅保留各簇中心文章全文（非中心仅预览）

## 配置文件总览
- 模型配置: `config/secrets.yaml -> models.*`
- 阈值配置: `config/settings.yaml -> thresholds.*`
- 运行开关: `config/settings.yaml -> pipeline.* / runtime.*`
