# Evaluation run 20261129_160715_pilot2

Split: dev · repeats: 1 · model override: small

| Variant | Model | Top-1 (95% CI) | Top-3 | Policy violations | Traps recommended | Scam recall | Decoy FPR | Arithmetic errors | Naturalness | Median latency | Cost/query |
|---|---|---|---|---|---|---|---|---|---|---|---|
| full | openai/gpt-oss-20b | 62% (0.423-0.808) | 73% | 23% | 23% | 88% | 50% | 0% | – | – s | $0.0004 |

## Top-1 accuracy by query type

| Variant | Category | Queries | Top-1 |
|---|---|---|---|
| full | complex | 11 | 55% |
| full | consultative | 5 | 60% |
| full | memory | 4 | 50% |
| full | simple | 6 | 83% |
