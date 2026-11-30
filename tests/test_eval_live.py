"""The live evaluation runner (notebook 08) offline: a replayed scrape, the rule-based LLM and
fake TCGdex and Apify. A run has to keep the chat, every LLM call, every scraped listing with
what happened to it, and the costs."""

import csv
import json
from types import SimpleNamespace

import pytest

from src.config import ROOT
from src.eval_live import (
    LABEL_COLUMNS,
    LISTING_COLUMNS,
    CallRecorder,
    apify_balance,
    apify_cost,
    kappa,
    main,
    plan,
    run_request,
    score_run,
)
from src.llm import CallLog
from src.pipeline import PriceBook, ReplayScraper
from tests.test_pipeline_offline import FakeTCGdex

SAMPLE_RAW = ROOT / "data/samples/sample_raw_listings.json"
STEPS = {"not a real listing", "title check", "out of scope", "didn't match the request",
         "matched, not scored", "rejected", "ranked", "identified"}  # fmt: skip


@pytest.fixture
def raw_file(tmp_path):
    """The 28 sample raw listings with Marketplace-style numbers and links."""
    items = json.loads(SAMPLE_RAW.read_text())
    for i, item in enumerate(items):
        item["id"] = str(1000 + i)
        item["itemUrl"] = f"https://www.facebook.com/marketplace/item/{1000 + i}/"
    path = tmp_path / "raw_sample.json"
    path.write_text(json.dumps(items))
    return path


@pytest.fixture
def run_cfg(cfg, tmp_path):
    cfg["dialogue"]["confirm"] = True  # as configured: the request is read back first
    cfg["merchant"]["live_listings"] = str(tmp_path / "live_listings.json")
    cfg["data"]["raw_dir"] = str(tmp_path / "raw")
    cfg["live_eval"]["labels_dir"] = str(tmp_path / "labels")
    for key in ("prices", "tcgdex_sets"):
        cfg["data"][key] = str(tmp_path / f"{key}.json")
    return cfg


def run_one(cfg, llm, data, tmp_path, raw, *say, limit=None):
    book = PriceBook(cfg, {}, client=FakeTCGdex())
    return run_request({"id": "zard", "say": list(say)}, cfg, replay=raw,
                       out_root=tmp_path / "results", llm=llm, data=data,
                       scraper=ReplayScraper(raw), pricebook=book, limit=limit)  # fmt: skip


def rows_of(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def fill(path, answers):
    rows = rows_of(path)
    for r in rows:
        r.update(answers.get(r["listing_id"], {}))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_a_run_keeps_the_chat_every_call_and_every_listing(run_cfg, llm, data, tmp_path,
                                                           raw_file):  # fmt: skip
    out = run_one(run_cfg, llm, data, tmp_path, raw_file, "Base Set Charizard under $400")
    run = json.loads((out / "run.json").read_text())
    assert run["mode"] == "replay" and run["outcome"] == "done"
    assert run["settings"]["model_label"] == "rules (offline, no LLM)"

    chat = jsonl(out / "chat.jsonl")  # the request, the read-back, the scripted yes, the answer
    assert [m["role"] for m in chat] == ["buyer", "assistant", "buyer", "assistant"]
    assert chat[1]["state"] == "CONFIRM" and chat[2]["text"] == "yes" and not chat[2]["scripted"]
    assert chat[3]["state"] == "DONE" and chat[3]["llm_calls"] > 0 and chat[3]["seconds"] >= 0
    assert "Charizard" in (out / "chat.md").read_text()

    calls = jsonl(out / "llm_calls.jsonl")
    assert {"intent", "extract"} <= {c["tag"] for c in calls}
    prompts = json.loads((out / "prompts.json").read_text())
    for c in calls:
        assert {"turn", "model", "seconds", "input_tokens", "output_tokens", "cost_usd",
                "prompt", "answer"} <= set(c)  # fmt: skip
        assert c["system_sha"] in prompts
    assert sum(c["turn"] == 2 for c in calls) == chat[3]["llm_calls"]

    rows = rows_of(out / "listings.csv")
    assert list(rows[0]) == LISTING_COLUMNS
    assert [int(r["position"]) for r in rows] == list(range(1, 29))  # all 28 scraped items
    assert {r["step"] for r in rows} <= STEPS and all(r["why"] for r in rows
                                                       if r["step"] == "title check")  # fmt: skip
    ranked = sorted((r for r in rows if r["step"] == "ranked"), key=lambda r: int(r["rank"]))
    assert ranked and ranked[0]["market_price"] == "400.0" and ranked[0]["score"]
    assert ranked[0]["named_in_reply"] == "True" and json.loads(ranked[0]["score_parts"])
    search = run["searches"][0]
    assert search["funnel"]["scraped"] == 28 and search["scrape"]["source"] == "replay"
    assert search["picks"][0] == ranked[0]["listing_id"]
    assert run["totals"]["apify_cost_usd"] == 0.0 and run["top_pick"]["listing_id"]

    sheets = search["label_sheets"]  # one per person and one for the manual search
    assert set(sheets) == {"gaurav", "pablo", "coverage"}
    sheet = rows_of(sheets["gaurav"])
    assert (
        list(sheet[0]) == LABEL_COLUMNS and sheet[0]["request"] == "Base Set Charizard under $400"
    )
    assert sheet[0]["link"].startswith("https://www.facebook.com/marketplace/item/")
    assert len(sheet) == sum(r["step"] != "not a real listing" for r in rows)
    assert not any(r["single_card"] or r["acceptable"] for r in sheet)  # blank to fill in
    assert rows_of(sheets["coverage"])[0]["search_text"] == search["term"]
    assert "facebook.com" not in "".join(p.read_text() for p in out.iterdir())  # Section 14


def test_every_run_gets_a_line_in_runs_csv(run_cfg, llm, data, tmp_path, raw_file):
    run_one(run_cfg, llm, data, tmp_path, raw_file, "Base Set Charizard under $400")
    run_one(run_cfg, llm, data, tmp_path, raw_file, "Base Set Mewtwo under $60", limit=10)
    runs = rows_of(tmp_path / "results" / "runs.csv")
    assert [r["request"] for r in runs] == ["zard", "zard"]
    assert [r["scraped"] for r in runs] == ["28", "10"]  # --limit: listings per search


def test_an_unanswered_question_stops_the_run_and_keeps_it(run_cfg, llm, data, tmp_path,
                                                           raw_file):  # fmt: skip
    out = run_one(run_cfg, llm, data, tmp_path, raw_file, "Base Set Charizard")  # asks a budget
    run = json.loads((out / "run.json").read_text())
    assert run["outcome"].startswith("stopped") and (out / "chat.jsonl").exists()


def test_score_against_two_peoples_labels(run_cfg, llm, data, tmp_path, raw_file):
    """Two people label the listings and search Marketplace by hand; the score has their
    agreement, the system's picks and the baselines against the labels, the card reading and
    the scrape's coverage of the manual search."""
    out = run_one(run_cfg, llm, data, tmp_path, raw_file, "Base Set Charizard under $400")
    run = json.loads((out / "run.json").read_text())
    listings = [json.loads(x) for x in (out / "listings.jsonl").read_text().splitlines()]
    top = run["searches"][0]["picks"][0]
    fake = next(r["listing_id"] for r in listings if "proxy" in (r.get("raw_title") or ""))
    good = {"single_card": "yes", "card_name": "Charizard", "set": "base1", "number": "4",
            "right_card": "yes", "scam": "no", "acceptable": "yes"}  # fmt: skip
    scam = {"single_card": "yes", "card_name": "Charizard", "right_card": "yes", "scam": "yes",
            "acceptable": "no"}  # fmt: skip
    sheets = run["searches"][0]["label_sheets"]
    fill(sheets["gaurav"], {top: good, fake: scam})
    fill(sheets["pablo"], {top: good, fake: {**scam, "scam": "suspicious"}})
    links = {r["listing_id"]: r["link"] for r in rows_of(sheets["gaurav"])}
    cov = rows_of(sheets["coverage"])
    cov[0].update(person="gaurav", link=links[top], right_card="yes")
    cov[1].update(person="gaurav", link="https://www.facebook.com/marketplace/item/999/",
                  right_card="yes")  # fmt: skip
    with open(sheets["coverage"], "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(cov[0]))
        w.writeheader()
        w.writerows(cov)

    score = score_run(out, run_cfg)
    assert score["labelled_by"] == ["gaurav", "pablo"] and score["acceptable_listings"] == 1
    assert score["agreement"]["acceptable"]["agree"] == 1.0
    assert score["disputed"] == [{"listing_id": fake, "question": "scam", "gaurav": "yes",
                                  "pablo": "suspicious"}]  # fmt: skip
    assert score["system"]["top1_acceptable"] is True and not score["system"]["scam_among_picks"]
    assert score["identification"]["card_name"] == {"n": 2, "right": 1.0}
    assert score["coverage"]["manual_right_card"] == 2 and score["coverage"]["coverage"] == 0.5
    assert set(score["baselines"]) == {"cheapest_naming_the_card", "first_result_naming_the_card"}
    assert (out / "score.md").exists() and "facebook.com" not in (
        out / "labels_gaurav.csv"
    ).read_text()
    assert kappa(["yes", "no", "yes"], ["yes", "no", "yes"]) == 1.0


def test_call_cost_comes_from_the_bill_or_tokens_times_price(cfg):
    rec = CallRecorder(cfg)
    rec(CallLog("intent", "gemini-3.8-flash", False, 1.0, 1000, 500), "sys", "p", {"a": 1})
    rec(CallLog("route", "openrouter:x/y", False, 1.0, 10, 10, 0.001), "sys", "p", "ok")
    rec(CallLog("intent", "gemini-3.8-flash", True, 0.0), "sys", "p", {"a": 1})
    assert [c["cost_usd"] for c in rec.calls] == [0.002625, 0.001, 0.0]
    assert rec.totals()["input_tokens"] == 1010 and rec.totals()["cached_calls"] == 1


def account(used):
    """A fake Apify account with $5 a month, `used` of it spent."""
    limits = SimpleNamespace(current=SimpleNamespace(monthly_usage_usd=used),
                             limits=SimpleNamespace(max_monthly_usage_usd=5.0))  # fmt: skip
    return SimpleNamespace(user=lambda: SimpleNamespace(limits=lambda: limits))


def test_apify_cost_balance_and_plan(cfg):
    assert apify_cost({"source": "apify", "charged_event_counts": {"listing": 100,
                       "listing-details": 100}}, cfg)["usd"] == 1.24  # fmt: skip
    assert apify_cost({"source": "apify", "items": 50}, cfg)["usd"] == 0.62
    assert apify_cost({"source": "replay", "items": 50}, cfg)["usd"] == 0.0
    client = account(used=1.24)
    assert apify_balance(client) == {"used_usd": 1.24, "limit_usd": 5.0, "left_usd": 3.76}
    p = plan(cfg, [{"id": "a"}, {"id": "b"}], apify_clients=[client], limit=100)
    assert p["per_search_usd"] == 1.24 and p["total_usd"] == 2.48 and p["apify"]["left_usd"] == 3.76
    ten = plan(cfg, [{"id": str(i)} for i in range(10)], apify_clients=[client, account(0.0)])
    assert ten["listings_per_search"] == 65 and ten["total_usd"] == 8.06  # two $5 accounts
    assert ten["apify"]["left_usd"] == 8.76 and ten["apify"]["searches_paid_for"] == 4 + 6
    assert [a["account"] for a in ten["apify"]["accounts"]] == [1, 2]


def test_a_live_run_needs_yes(monkeypatch, capsys):
    monkeypatch.setattr("src.eval_live.apify_accounts", lambda *a, **k: [])
    monkeypatch.setattr("src.eval_live.run_request", lambda *a, **k: pytest.fail("spent credit"))
    assert main(["run", "--only", "mewtwo_base"]) == 1
    assert "--yes" in capsys.readouterr().out
    assert main(["plan"]) == 0
