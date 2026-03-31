# 07 Acceptance Checklist

## Functional
- [ ] Can read `reports/latest.json`.
- [ ] Can read dossier or fallback to `full_text`.
- [ ] Can select 12-20 deep-analysis items.
- [ ] Agent A/B output valid JSON.
- [ ] Debate runs with fixed 3 rounds.
- [ ] Agent C outputs final report.
- [ ] Publisher writes markdown/json/html.

## Quality
- [ ] A includes impact chain and risk.
- [ ] B includes novelty/anomaly and false alarm risk.
- [ ] Final report includes consensus and disagreements.
- [ ] Pipeline still outputs report under partial failures.

## Engineering
- [ ] All intermediate artifacts persisted.
- [ ] Logs are traceable by run ID.
- [ ] One-day replay is possible.
