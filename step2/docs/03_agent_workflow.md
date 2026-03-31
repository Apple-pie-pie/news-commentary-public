# 03 Agent Workflow

## 1. Loader
- Read `reports/latest.json`.
- Validate top-level and `agent_feed`.
- Read dossier via `dossier_path`; fallback to `full_text`.

## 2. Normalizer
- Clean whitespace and truncate long body.
- Normalize related articles.
- Build one standardized `analysis_input_text` package.

## 3. Router
- Sort by `importance_score` descending.
- Pick top 12 as base.
- Add 4-8 by cluster diversity.
- Filter short/dirty records.

## 4. Agent A
- Generate hot-topic impact JSON.
- Persist to `outputs/agent_runs/.../*.a_initial.json`.

## 5. Agent B
- Generate novelty/anomaly JSON.
- Persist to `outputs/agent_runs/.../*.b_initial.json`.

## 6. Debate (Fixed 3 Rounds)
- Round 1: A/B initial drafts.
- Round 2: cross critique.
- Round 3: patch-only revisions.

## 7. Agent C
- Synthesize A/B + critiques + patches.
- Produce final report JSON.

## 8. Publisher
- Emit markdown/json/html final report.

## 9. Failure Policy
- Any item-level failure should not block whole-day output.
- C failure triggers fallback structured summary report.
