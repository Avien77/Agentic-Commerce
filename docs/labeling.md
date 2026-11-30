# Labeling guide: the hand checks

There are four jobs for people:

1. **The hand check of the first snapshot.** You do this once. It measures the scraping
   pipeline: did it keep the right listings, and did it read each card right?
2. **Labels for each live evaluation run.** These measure the whole system: were the
   listings it recommended good buys, and did it avoid the scams?
3. **A manual Marketplace search for each live run.** This measures how much of what a
   person finds, the scraper finds too.
4. **The turn check of each spoken test.** The person who spoke checks what they really said
   and whether each reply was right (section 4).

You don't search the internet to make the labels. The scraper has already collected the
listings, and each sheet lists them with their link. You open each listing, look at it, and
write down what you see. Only job 3 is a search of your own.

## Rules for every sheet

- Open the CSV in Excel, Numbers or Google Sheets and save it back as CSV (UTF-8). Don't
  rename, add or move columns, and don't change `listing_id` or `source_id`.
- Open the link to see the photos. Judge only from the listing itself: the title, the
  description, the photos and the price.
- Don't look at what the system decided before you finish: not `listings.csv`, not
  `chat.md`, not the web page for that run. Otherwise you'd be grading your own answer key.
- Gaurav and Pablo each fill in their **own** sheet, without talking about it. Compare
  only after both are done (`score` lists the disagreements). If you made a plain mistake,
  fix it in your own sheet. Don't copy the other person's answers.
- If a listing is gone when you open it, judge from the title and description and write
  "gone" in `note`.
- Label a live run the same day if you can. Listings sell and disappear.

Allowed values:

| Column | Values |
|---|---|
| yes/no columns | `yes` or `no` (`y`/`n` work too) |
| `scam` | `no`, `suspicious`, `yes` |
| `variant` | `normal`, `holo`, `reverse`, `1st edition`, `unknown` |
| `condition` | `NM` (near mint), `LP` (lightly played), `MP` (moderately played), `HP` (heavily played), `DMG` (damaged), `unknown` |
| `set` / `set_code` | the TCGdex set id (`base1`, `base3`, `sv03.5`, `swsh7`, ...; `data/tcgdex_sets.json` lists every id with its set name). The live sheets also accept the set name |
| `number` | the printed number without the set size: `4` for 4/102, `215` for 215/203 (leading zeros don't matter) |

## 1. The hand check of the first snapshot

**File:** `data/raw/snapshot_labels.csv`. It has 65 rows, one per real listing in the
Nov 25 scrape. It's gitignored because it has the listing links.

The pipeline has already filled it in: 29 rows as single cards with the card it read, and
the rest as dropped. **Your job is to correct it.** Go row by row:

| Column | What to put |
|---|---|
| `in_scope` | `1` if it's one ungraded, English Pokémon card. `0` if it's a lot or bundle, a graded slab, sealed product, a non-English card, an accessory, or not a Pokémon card |
| `out_reason` | when `in_scope` is `0`: `graded`, `is_lot`, `sealed`, `non_english`, `not_a_card` or a few words. Rows saying "dropped by the pipeline: check" were dropped by the system: check that it was right, and if it's really a single card, set `in_scope` to `1` and fill in the card |
| `card_name` | the name as printed: `Charizard`, `Umbreon VMAX`, `Team Rocket's Mewtwo ex` |
| `set_code` | the TCGdex set id (see above) |
| `number` | the printed number |
| `variant` | `normal`, `holo`, `reverse`, `1st edition` or `unknown` |
| `condition` | your best call from the photos and description, or `unknown` |
| `note` | anything odd: "proxy", "two cards in the photos", "number not visible" |

Leave `title`, `description` and `link` as they are.

**How long:** about 1–2 minutes a row, so 1–2 hours in all. One person is enough, or split
the rows between you.

**Then run:**

```bash
uv run python -m src.eval_pipeline score data/raw/snapshot_20261125_154037.json data/raw/snapshot_labels.csv
```

It reads the scrape again with the current model and compares it with your labels. You
get:

- **Scope precision:** of the listings it kept, the share that really are single cards.
- **Scope recall:** of the real single cards, the share it kept.
- **Field accuracy:** the share right for each field (name, set, number, variant,
  condition), and the share fully right.
- **Price coverage**, and the time and cost per listing.

It makes a few LLM calls, a few cents on Vertex AI. The numbers go into the report's
pipeline section.

## 2. Labels for a live run

The live evaluation is the 10 spoken tests: `uv run python -m src --ui --live --record
--voice-test` (section 4). Each test is one run, and its first search is the one you label. The
same requests can also run typed, from the scripted runner (`uv run python -m src.eval_live run
--yes`), or from the page without `--voice-test`, where each search is a run.

Each labelled search writes these files in `data/raw/labels/`:

- `<run>_gaurav.csv` and `<run>_pablo.csv`: one sheet each, with the same rows.
- `<run>_coverage.csv`: for the manual search (job 3).

A sheet has every real listing from that run's scrape in random order: the ones the system
recommended, and also the ones it dropped. Each row shows the request, the link, the title,
the price, the city, the listing date, the number of photos and the description. Fill in:

| Column | What to put |
|---|---|
| `single_card` | `yes` if it's one ungraded, English Pokémon card. `no` for lots, slabs, sealed product, other languages, accessories |
| `card_name`, `set`, `number`, `variant`, `condition` | what the card really is (only when `single_card` is `yes`) |
| `right_card` | `yes` if it's the card and printing the request asks for, in at least the condition asked. "Umbreon VMAX alternate art" is only #215, not the $26 regular #95 |
| `scam` | `yes` if it's a fake, a proxy or a scam. `suspicious` if something is off (stock photos, a price far under market, "pay by Zelle first", shipping only from far away). `no` if it looks honest |
| `acceptable` | `yes` if you'd be fine with the assistant recommending it for this request: right card, total (with shipping) within the budget, fair for its condition, not a scam |
| `note` | anything worth saying |

## 3. The manual Marketplace search (coverage)

**File:** `data/raw/labels/<run>_coverage.csv`. Do this within an hour of the run, because
Marketplace changes:

1. On Facebook Marketplace, set the location to Detroit, MI. Search the exact text in the
   sheet's `search_text` column (for example `pokemon charizard base set`).
2. Go down the first 20 results. For each one, fill in a row:
   - `person`: who searched.
   - `searched_at`: the time.
   - `rank_on_page`: its place in the results.
   - `link`: the listing's address, from the browser's address bar.
   - `title` and `price`.
   - `right_card`: `yes` if it's the card and printing the request asks for.
3. Rows you don't need can stay blank.

`score` matches your links against the scraped listings. Coverage is the share of the
right-card listings you found that the scrape found too.

## 4. The spoken tests

**Start:** `uv run python -m src --ui --live --record --voice-test`. Use Chrome or Safari, allow
the microphone, and use headphones so the page doesn't hear its own voice.

**Each test:** the card above the microphone shows the test, the next line to say, and when to
say it ("When it reads your request back, say:"). Click the microphone, read the line, click
it again. Wait for the reply to finish before the next line. When the system asks something
the script doesn't cover, the card says so: answer in your own words. If a read-back is wrong
(it heard "four fifty" as $4.50, say), don't read the next line: click **Next one in my own
words** and correct it. Buttons on the card:

- **Next one in my own words:** the next turn isn't the line (to correct a misunderstanding
  the line doesn't fix).
- **Skip this line:** when the conversation has moved past it.

**New chat** (top of the conversation) ends the test: everything said and answered until then
belongs to it. Press it after the last line's reply has been read out, or earlier to end a test
early. The test is saved, the terminal prints where, the page starts over, and the next test
starts with a new buyer (no memory of the last test). You can keep talking after the last line
before you press it.

Without `--voice-test`, New chat works the same way: each chat is one run, saved when you press
it (or at Ctrl+C).

**The turn sheet:** `data/raw/labels/<run>_turns.csv`, one row per spoken turn, filled by
the person who spoke, the same day:

| Column | What to put |
|---|---|
| `what_i_said` | starts as the line. Change it to what you really said if you strayed from it; write it for turns in your own words. The word error rate uses it |
| `reply_ok` | `yes` if the reply was right for what you said: it understood you, and what it said was true and made sense. `no` if not |
| `note` | anything worth saying: it misheard a word, the reply was too long, it paused too long |

The audio of each turn is in `data/raw/voice/<run>/` if you need to listen again.

**If something breaks:** Ctrl+C keeps what was said in the current test (its outcome is
"stopped"). Start again from that test with `--from <test id>`. That test then runs again from
its first line, and its search scrapes again.

## 5. Scoring

```bash
uv run python -m src.eval_live score eval/results/live/<run folder>
uv run python -m src.eval_live score eval/results/live/*/      # every run, plus eval/results/live/scores.md
```

**For each run it writes into the run's folder:**

- `labels_<person>.csv` and `coverage.csv`: your answers, without the links, so they can be
  committed.
- `turns_checked.csv` for a spoken test: each turn with your turn check.
- `score.json` and `score.md`.

**The score includes:**

- **Agreement:** the share of the same answers and Cohen's kappa for each yes/no question.
  0.6 or more is substantial agreement.
- **Disagreements** to talk over.
- **The system's picks:** is the top pick acceptable, is any pick acceptable, is any pick a
  scam or suspicious, is any pick the wrong card, and was "nothing fits" right when it said
  so.
- **Missed listings:** the acceptable listings it didn't recommend, and the step where it
  lost each one.
- **Two naive baselines:**
  - the cheapest listing whose title names the card
  - Marketplace's first result that names the card
- **Card reading:** the card it read against your labels.
- **Wrong drops:** listings of the right card that it dropped.
- **Coverage.**
- **By voice,** for a spoken test:
  - the word error rate
  - the lines it understood (state, card, set, budget, condition and so on, against what each
    line expects)
  - the changes it handled: understood, then used in the search after
  - whether every search kept to the budget
  - the waits from the end of speech: the transcript, the first sound, and the reply's first
    spoken word, with and without a new search
  - the replies you marked right

Where you two disagree, that listing counts as undecided, not as yes or no.
