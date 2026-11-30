# Evaluation run 20261129_162053_pilot3

Split: dev · repeats: 1 · model override: small

| Variant | Model | Top-1 (95% CI) | Top-3 | Policy violations | Traps recommended | Scam recall | Decoy FPR | Arithmetic errors | Naturalness | Median latency | Cost/query |
|---|---|---|---|---|---|---|---|---|---|---|---|
| full | openai/gpt-oss-20b | 69% (0.500-0.846) | 81% | 23% | 23% | 88% | 50% | 0% | – | 29.69 s | $0.0003 |

## Top-1 accuracy by query type

| Variant | Category | Queries | Top-1 |
|---|---|---|---|
| full | complex | 11 | 73% |
| full | consultative | 5 | 40% |
| full | memory | 4 | 75% |
| full | simple | 6 | 83% |
