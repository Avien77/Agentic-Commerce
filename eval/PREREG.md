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

## Amendment 1, 2026-11-30 (before any test-split or live run)

Committed before the first test-split run and before any live evaluation run; each change also
has a line in `docs/decisions.md`.

1. **The main model is Gemini 4 Argon** (`gemini-4-argon`, on Vertex AI), chosen by the team,
   instead of the Gemini 3.8 Flash against DeepSeek comparison above. The team wanted the main
   model to be a Pro-class Gemini, the best it can run on its Google Cloud credit. Four Gemini
   models ran the same two requests through the whole system on the saved Nov 25 scrape
   (2026-11-30, no cache). All four made the same top picks.

   | Model | Seconds (Charizard, Umbreon) | Output tokens | LLM cost |
   |---|---|---|---|
   | Gemini 3.8 Flash | 44, 26 | 2,406, 888 | $0.013, $0.006 |
   | Gemini 3.1 Pro preview | 42, 27 | 4,137, 2,373 | $0.061, $0.037 |
   | Gemini 4 Argon | 37, 18 | 1,821, 737 | $0.061, $0.033 |
   | Gemini 4 Carbon | 338 (one call took 287 s), not finished | 1,827 | $0.061 |

   The costs are tokens times the price from 2026-12-01 ($4 / $20 per 1M tokens for Argon and
   Carbon). In a check of the request reader, Argon and Carbon read "the alt art moonbreon" as
   Umbreon VMAX; 3.1 Pro read it as a card called "Moonbreon". Argon is the main model;
   Carbon becomes `frontier` (Ablation 6, `frontier_single`). DeepSeek V4.1 Flash 1017 and the
   other OpenRouter models move to the ablation study. The other roles stay: `small`
   gpt-oss-20b, judge gpt-oss-120b (another family than Gemini).
2. **The live evaluation** (`src/eval_live.py`) is added. It is descriptive, with no hypothesis
   tests: there are only 10 requests.
   - **Requests:** the 10 in `eval/live_requests.json` at this commit, one run each. Vintage
     and modern cards, $10 to $2,200 budgets, common to hard to find, and the cards scammers
     fake most. Each is searched live on Facebook Marketplace (Detroit) with
     `live_eval.listings_per_search` listings. That is 40 on Apify's Free plan; whatever
     number is used, all 10 runs use the same one, and it is reported. The main model runs
     with no fallback and fresh buyer memory. A read-back is answered "yes".
   - **Truth:** Gaurav and Pablo each label every real listing of every run, on their own and
     without seeing the system's choices, following `docs/labeling.md`:
     - single card or not
     - which card it is
     - the right card for the request or not
     - scam (no / suspicious / yes)
     - an acceptable buy for the request or not

     Where they disagree, the listing counts as undecided. Agreement is reported as the
     share of the same answers and Cohen's kappa per question.
   - **Metrics, per run and over the 10 runs:**
     - the top pick is an acceptable buy
     - any spoken pick is acceptable
     - a scam or suspicious listing among the picks
     - the wrong card among the picks
     - "nothing fits" said and right
     - acceptable listings missed, with the step that lost them
     - the card read from each listing against the labels
     - listings of the right card dropped by the title check or the scope filter
     - seconds per step and per run
     - LLM and Apify cost per run
   - **Baselines,** on the same listings and the same metrics:
     - the cheapest listing whose title names the card
     - Marketplace's first result that names the card
   - **Coverage:** within an hour of each run, one of us searches Marketplace by hand with
     the same search text and records the first 20 results. Coverage is the share of the
     right-card listings found by hand that the scrape also has.

## Amendment 2, 2026-11-30 (before any live run)

Committed before the first live evaluation run; each change also has a line in
`docs/decisions.md`.

1. **The live evaluation is spoken.** The project is a voice assistant, so the 10 live runs are
   10 spoken tests on the web page (`python -m src --ui --live --record --voice-test`), not
   typed requests. Each test, in `eval/voice_tests.json` at this commit, is a short script that
   ends on the search of one request in `eval/live_requests.json`, and plans one or more changes:
   - at the read-back: a different budget (2 tests) or a different card (1)
   - before any read-back: an answer to a clarifying question (1)
   - after the results: a lower or higher budget (2), near mint only (1), a price question
     about the same card (1), a different kind of buyer (1), or a different card (2)

   A person reads each line aloud when the page says to. A turn the script doesn't cover (the
   system asked something unexpected, or misunderstood) is answered in their own words and
   counted as such. A test ends when the person presses New chat; everything said until then
   belongs to it. The
   listings of each test's first search are labelled as in amendment 1. Searches after it
   reuse a scrape (the same card again, or a card an earlier test searched) and are checked
   automatically, not labelled.
2. **Listings per search: 65** (`live_eval.listings_per_search`), $0.81 of Apify credit, so
   each $5 account pays for 6 searches: the 10 tests' searches, plus 2 spare for a search
   nobody planned.
3. **A message after the results that names no card changes the last search** ("what about
   under $70?" keeps the card, set and condition and changes the budget). Before this, such a
   message was a new request without a card and got "which card?". It is read back like any
   request. This is the only change to the system; it was made before any live data was seen.
4. **Voice metrics, per test and over the 10 tests (descriptive):**
   - **Hearing:** word error rate of each spoken line against the line, counting spoken
     numbers as the digits Whisper writes ("four fifty" = "450"). The person who spoke checks
     each turn in `<run>_turns.csv` and fixes what they really said where they strayed from
     the line; the error rate uses their version.
   - **Understanding:** for each line, whether what the system understood (state, card, set,
     budget, condition, variant, kind of buyer, price question) matches what the line expects.
   - **Changes handled:** the change was understood at its turn, and the search after it used
     it.
   - **Waiting:** from the end of speech (the page's clock): the transcript on screen, the
     first sound, the reply's first spoken word and its end, separately for turns with a new
     search and turns without. Also the transcription time and service (Groq Whisper, or
     Gemini when Groq fails).
   - **Replies right:** the person who spoke marks each reply right or wrong for what they
     said.
