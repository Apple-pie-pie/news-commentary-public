# News Agent System (HF-Only)

## Overview

This project runs a Hugging Face based multi-agent financial analysis pipeline.

Current chain:

1. Load latest reports from `reports/`
2. Build whole-report input from top selected items
3. Translate source text to English (Agent C model)
4. Agent A and Agent B produce structured analysis
5. Run 3 rounds of cross-critique and revision
6. Agent D writes final English long-form article
7. Translate final article back to Chinese (Agent C model)
8. Publish final outputs and sync to COS

## Models

- Agent A: `meta-llama/Llama-3.2-1B`
- Agent B: `Jackrong/Qwen3.5-27B-Claude-4.6-Opus-Reasoning-Distilled`
- Agent C (translation): `tencent/HY-MT1.5-1.8B`
- Agent D (writing): `bigscience/bloom`

## Environment

Use `.env.example` as template. Create your local `../step0/secrets.env` from `../step0/secrets.env.example`, or inject the same values through environment variables. Required keys:

- `HF_API_BASE`
- `HF_API_KEY`
- COS credentials (`COS_SECRET_ID`, `COS_SECRET_KEY`)

Optional performance keys:

- `PIPELINE_SKIP_WARMUP=1`
- `PIPELINE_WHOLE_REPORT_ITEMS=100`

## First-time Setup

首次使用 step2 时，先安装本步骤全部 Python 依赖，再开始跑流水线。

如果你当前就在 `step2` 目录：

```bash
pip install -r requirements.txt
```

如果你在仓库根目录：

```bash
pip install -r step2/requirements.txt
```

如果你希望首次正式运行时不再临时下载或冷启动模型，继续执行下面两步，把 step2 用到的 Hugging Face 模型提前下载并预热：

```bash
python scripts/download_hf_models.py
python scripts/warmup_models.py
```

说明：

1. `download_hf_models.py` 会预下载 agent A、B、C 对应模型。
2. `warmup_models.py` 会在下载后做一次轻量调用，减少正式分析时的首次加载开销。
3. agent D 走的是 DeepSeek API，不存在本地模型下载这一步。

## Quick Start

```bash
python scripts/run_daily_pipeline.py
```

## Key Output Artifacts

- `outputs/agent_runs/<run_date>/<run_id>/final_article_en.txt`
- `outputs/agent_runs/<run_date>/<run_id>/final_article_zh.txt`
- `outputs/agent_runs/<run_date>/<run_id>/final_translation_artifacts.json`
- `outputs/final_reports/latest_readable.txt` (Chinese final article)
