# 08 Input And Output Specification

## 1) Input Root (Upstream)

Input is read from `reports/` only. The pipeline does not overwrite these files.

- Latest text report (upstream): `reports/final/latest.md`
- Latest structured data (upstream): `reports/latest.json`
- Daily input archives (upstream): `reports/YYYY/MM/DD/latest.json`
- Input result metadata (if provided by upstream): `reports/YYYY/MM/DD/result-{run_id}.json`
- Input article dossier (if provided by upstream): `reports/YYYY/MM/DD/articles/YYYY-MM-DD/article_{id}.json`

## 2) Output Root (This Pipeline)

All generated artifacts are written under `outputs/`.

## 3) Final Text Outputs

- Latest markdown: `outputs/final_reports/latest.md`
- Permanent markdown (timestamp): `outputs/final_reports/document-YYYYMMDDTHHMMSS.md`
- Permanent markdown (run id): `outputs/final_reports/document-{run_id}.md`
- Date snapshot markdown: `outputs/final_reports/YYYY-MM-DD.md`
- Convenience html: `outputs/final_reports/latest.html`

`latest.md` includes a machine-readable JSON code block at the end.

## 4) Structured JSON Outputs

- Latest structured JSON: `outputs/structured/latest.json`
- Daily structured snapshot: `outputs/structured/YYYY/MM/DD/latest.json`

## 5) Run Metadata Output

- `outputs/structured/YYYY/MM/DD/result-{run_id}.json`
- Required fields include: `fetched`, `reported`, `window`, `run_id`

## 6) Article Dossier Output

- `outputs/structured/YYYY/MM/DD/articles/YYYY-MM-DD/article_{id}.json`

## 7) Downstream Contract (Recommended)

- Read latest text report: `outputs/final_reports/latest.md`
- Read latest structured output: `outputs/structured/latest.json`
