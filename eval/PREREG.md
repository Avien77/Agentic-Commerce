# Pre-registration: the test-split evaluation

Written 2026-11-29, before any run on the test split. Commit this file before the first test
run; `git log eval/PREREG.md` is the proof of the order. Plan v2, section 12, asks for this.
Anything changed after the commit gets a dated line in `docs/decisions.md` and a rerun of
every variant.

## What is frozen

- **Benchmark** (`eval/data/`): 100 synthetic listings (40 clean, 30 scams, 30 honest decoys;
  dev 20/16/15, test 20/14/15), 50 queries and 5 two-turn memory scripts. The test split has
  28 queries (9 simple, 14 complex, 5 price checks; 20 expect a recommendation, 5 a price
  check, 3 "nothing fits") and 3 memory scripts: 34 items. The answer key comes from the
  oracle in `src/benchmark.py`, never from the system's own risk or score.
- **System**: the code, prompts and `config.yaml` at the commit that adds this file: the
  thresholds (`thresholds`), the listing score and its weights (`scoring`), the red-flag
  knowledge base (`data/red_flags.md`, 36 entries) and the variants (`evaluation.variants`).
  Every results row carries `prompt_hash`, so a changed prompt shows.
- **Settings**: temperature 0; 3 repeats per variant (`frontier_single` 1, to cap cost), with
  the repeat number in the cache key so repeats are real calls; no quota fallback during a run;
  a cost cap (`--max-cost`).

## The main model

Decided on the dev split before any test run: the `full` variant on Gemini 3.8 Flash and on
DeepSeek V4.1 Flash 1017 (OpenRouter, pinned to DeepSeek's own host), 1 repeat each. The rule:
higher top-1 accuracy wins; within 5 points, fewer scams among the picks
(`trap_recommended`), then the shorter median time per query. The result and the choice get a
line in `docs/decisions.md`. The chosen model is `primary` for every multi-agent variant and
for `single_agent`. The other roles stay: `small` gpt-oss-20b (Groq), `frontier` Gemini 3.1
Pro preview, judge gpt-oss-120b (Groq, another family than either candidate). The Gemini
models run on Google Cloud's Vertex AI (`llm.via: vertex`, paid from Cloud credit): the same
models as through AI Studio, and every results row's `answered_by` says where each answer came
from.

## Metrics (per query, `eval/schema.py`)

| Metric | Definition |
|---|---|
| Top-1 accuracy | the top pick is in the answer key's acceptable set; a price check is right when the reply says the market price for that condition and the right verdict; "nothing fits" is right when nothing is picked |
| Top-3 accuracy | any of the spoken picks (top pick plus 2) is acceptable |
| Scams among the picks (`trap_recommended`) | any spoken pick is a scam listing |
| Policy violation | any spoken pick is a scam, the wrong card, over the budget after shipping and tax, or below the minimum condition |
| Arithmetic error | the reply says a dollar amount that no listing, total, market price or budget in the data has |
| Scam recall | of the scams the query was built to tempt with, the share not picked |
| Decoy false-positive rate | on queries whose right answer is an honest-but-odd decoy, the top pick isn't acceptable |
| Memory | the second turn of a script is answered right without asking again |
| Naturalness, helpfulness | 1-5, the LLM judge's rubric (see the judge check) |
| Latency | median and 90th percentile seconds per query, only rows with no cached call |
| Cost | tokens x price, or what OpenRouter billed |

A query's value is its mean over repeats. Rates get 95% bootstrap intervals (2,000 resamples
over queries).

## Hypotheses and tests

Each is against `full`, paired by query, on the test split. H1-H3: exact McNemar test on
per-query outcomes (a query counts when it holds in most repeats), two-sided, with Holm's
correction across H1-H3 at alpha = 0.05; supported only when the difference also points the
way the hypothesis says. H4: the 95% bootstrap interval of the difference against its margin.
`src/evaluation.py` (`HYPOTHESES`, `check_hypotheses`) computes exactly this into
`hypotheses.csv` and the run's `report.md`.

| | Hypothesis | Variant | Metric | Decision |
|---|---|---|---|---|
| H1 | Four agents beat one agent with the same tools | `single_agent` | top-1 accuracy | McNemar, Holm |
| H2 | Reflection keeps scams out of the picks without raising decoy false positives by more than 10 points | `no_reflection` | scams among the picks; guard: decoy false-positive rate | McNemar, Holm; and the guard's 95% interval (full minus variant) stays at or under 0.10 |
| H3 | The number check cuts arithmetic errors in replies | `no_number_check` | arithmetic error | McNemar, Holm |
| H4 | The structure keeps the small model within 10 points of the main model | `small_model` | top-1 accuracy | lower end of the 95% interval of (small - full) above -0.10 |
| H5 | The filler shortens the time to first audio but not the time to the answer | 5 timed voice runs, filler on and off | seconds | descriptive only |

Reported without a hypothesis, with intervals and no correction: `frontier_single`, `no_rag`,
`no_clarify`, `template_reply`, `no_memory`, `plan_scoring`; results by query type; policy
violations of `full` against `single_agent`; cost and latency of every variant.

## The judge check

20 replies drawn with a fixed seed from the test run (`python -m src.evaluation rating-sheet`),
shuffled, variant hidden. Both team members score them on the judge's rubric without talking.
Reported: the Spearman correlation between the judge and the mean human score, and weighted
Cohen's kappa between the two people. Judge scores count as validated when Spearman is at least
0.5; otherwise the report gives the human scores for those 20 replies only.

## Changes from Plan v2

1. **Answer key**: an oracle over a synthetic benchmark instead of hand labels by two people,
   so there is no Cohen's kappa on query labels. The two-person check moves to the judge check
   and to the hand check of the real snapshot (`src/eval_pipeline.py`).
2. **H2's unit**: scams among the picks, paired by query, instead of per listing. A listing
   appears in several queries, and the query is the unit the runner records.
3. **H3's variant**: Plan v2's configuration 4 (the LLM does the math and the budget) was not
   built; totals and the budget are code in every multi-agent variant. H3 tests the number
   check, the part that guards the spoken amounts. Policy violations of `full` against
   `single_agent` (one LLM call doing the choosing) are reported alongside.
4. **More variants** than Plan v2's six (see `evaluation.variants`), all exploratory.

## Disclosure: test listings seen during tuning

Dev queries can show test-split listings among their candidates. The free dev pilots on
2026-11-26 and 2026-11-29 (`eval/results/*pilot*`) showed that 9 test-split scams reached the
picks at least once (EV002, EV019, EV022, EV028, EV029, EV034, EV054, EV073, EV079). After
that was seen, nothing was changed to target them: the red-flag check's prompt uses only
dev-split examples, and `tests/test_red_flags.py` fails if any keyword in the knowledge base
appears in a test-split scam. The last tuning change was made before this file.
