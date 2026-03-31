# 01 Architecture

## 1. Scope

This document defines the v1 architecture for the daily multi-agent news analysis system.

Pipeline objective:

- Input -> Selection -> A/B Analysis -> Debate -> C Synthesis -> Publish -> Archive

## 2. System Components

1. Daily Report Producer (existing)
- Produces `reports/latest.json` and optional dossier files.

2. Agent Pipeline (this repo)
- Reads `latest.json`
- Selects deep-analysis candidates
- Runs Agent A/B/C and fixed debate rounds
- Emits final report and all intermediates

3. Storage Layer
- Local `outputs/` for replay
- Cloud object storage (COS) for persistence

## 3. Data Flow

1. Loader
- Input: `reports/latest.json`
- Output: `NewsRecord[]` with dossier fallback to `full_text`

2. Normalizer
- Input: `NewsRecord`
- Output: `NormalizedNews` with `analysis_input_text`

3. Router
- Input: `NormalizedNews[]`
- Output:
  - `deep_analysis_items`
  - `brief_items`
  - `skipped_items`

4. Agent A/B
- Input: `analysis_input_text`
- Output: strict JSON by schema

5. Debate
- Round 1: initial A/B drafts
- Round 2: cross critique A->B and B->A
- Round 3: patch revision by each side

6. Agent C
- Input: original context + A/B + critiques + patches
- Output: final synthesis JSON

7. Publisher
- Output files:
  - `outputs/final_reports/{date}/final_report.md`
  - `outputs/final_reports/{date}/final_report.json`
  - `outputs/final_reports/{date}/final_report.html`

## 4. Agent Responsibility Boundaries

- Agent A: Hot-topic identification, impact-chain, market implications, risks.
- Agent B: Novelty, anomaly, expectation gap, innovation signals, false alarm risk.
- Agent C: Synthesis only, no free re-analysis.

## 5. Operational Rules

- Agents consume normalized JSON-derived text, not raw HTML pages.
- Debate is fixed control-flow, not open-ended chat.
- All intermediate artifacts are persisted for replay.
- Any single-step failure must have fallback and should not block daily output.

## 6. Runtime Strategy

- Use persistent HTTP sessions to Hugging Face API for low-latency iterative debate.
- Load translation and writing models on demand by stage.
- Keep whole-report input size bounded for stability.

## 7. Observability

- Per-run `run_id`
- Structured logs for each stage
- Success/failure counts by stage
- Retry and fallback events captured in run logs
