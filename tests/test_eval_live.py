"""The live evaluation runner (notebook 08) offline: a replayed scrape, the rule-based LLM and
fake TCGdex and Apify. A run has to keep the chat, every LLM call, every scraped listing with
what happened to it, and the costs."""

import csv
import json
from types import SimpleNamespace

import pytest

from src.config import ROOT
from src.eval_live import (
    LISTING_COLUMNS,
    CallRecorder,
    apify_balance,
    apify_cost,
    main,
    plan,
    run_request,
)
from src.llm import CallLog
from src.pipeline import PriceBook, ReplayScraper
from tests.test_pipeline_offline import FakeTCGdex

RAW_FILE = ROOT / "data/samples/sample_raw_listings.json"
STEPS = {"not a real listing", "title check", "out of scope", "didn't match the request",
         "matched, not scored", "rejected", "ranked", "identified"}  # fmt: skip


@pytest.fixture
def run_cfg(cfg, tmp_path):
    cfg["dialogue"]["confirm"] = True  # as configured: the request is read back first
    cfg["merchant"]["live_listings"] = str(tmp_path / "live_listings.json")
    cfg["data"]["raw_dir"] = str(tmp_path / "raw")
    for key in ("prices", "tcgdex_sets"):
        cfg["data"][key] = str(tmp_path / f"{key}.json")
    return cfg


def run_one(cfg, llm, data, tmp_path, *say):
    book = PriceBook(cfg, {}, client=FakeTCGdex())
    return run_request({"id": "zard", "say": list(say)}, cfg, replay=RAW_FILE,
                       out_root=tmp_path / "results", llm=llm, data=data,
                       scraper=ReplayScraper(RAW_FILE), pricebook=book)  # fmt: skip


def jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_a_run_keeps_the_chat_every_call_and_every_listing(run_cfg, llm, data, tmp_path):
    out = run_one(run_cfg, llm, data, tmp_path, "Base Set Charizard under $400")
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

    with open(out / "listings.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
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

    with open(out / "label_sheet.csv", encoding="utf-8") as f:
        sheet = list(csv.DictReader(f))
    assert not {"step", "score", "rank", "risk_score", "card_name_found"} & set(sheet[0])
    assert len(sheet) == sum(r["step"] != "not a real listing" for r in rows)
    assert "facebook.com" not in "".join(p.read_text() for p in out.iterdir())  # Section 14


def test_every_run_gets_a_line_in_runs_csv(run_cfg, llm, data, tmp_path):
    run_one(run_cfg, llm, data, tmp_path, "Base Set Charizard under $400")
    run_one(run_cfg, llm, data, tmp_path, "Base Set Mewtwo under $60")
    with open(tmp_path / "results" / "runs.csv", encoding="utf-8") as f:
        runs = list(csv.DictReader(f))
    assert [r["request"] for r in runs] == ["zard", "zard"] and runs[0]["scraped"] == "28"


def test_an_unanswered_question_stops_the_run_and_keeps_it(run_cfg, llm, data, tmp_path):
    out = run_one(run_cfg, llm, data, tmp_path, "Base Set Charizard")  # no budget: it asks
    run = json.loads((out / "run.json").read_text())
    assert run["outcome"].startswith("stopped") and (out / "chat.jsonl").exists()


def test_call_cost_comes_from_the_bill_or_tokens_times_price(cfg):
    rec = CallRecorder(cfg)
    rec(CallLog("intent", "gemini-3.8-flash", False, 1.0, 1000, 500), "sys", "p", {"a": 1})
    rec(CallLog("route", "openrouter:x/y", False, 1.0, 10, 10, 0.001), "sys", "p", "ok")
    rec(CallLog("intent", "gemini-3.8-flash", True, 0.0), "sys", "p", {"a": 1})
    assert [c["cost_usd"] for c in rec.calls] == [0.002625, 0.001, 0.0]
    assert rec.totals()["input_tokens"] == 1010 and rec.totals()["cached_calls"] == 1


def test_apify_cost_balance_and_plan(cfg):
    assert apify_cost({"source": "apify", "charged_event_counts": {"listing": 100,
                       "listing-details": 100}}, cfg)["usd"] == 1.24  # fmt: skip
    assert apify_cost({"source": "apify", "items": 50}, cfg)["usd"] == 0.62
    assert apify_cost({"source": "replay", "items": 50}, cfg)["usd"] == 0.0
    limits = SimpleNamespace(current=SimpleNamespace(monthly_usage_usd=1.24),
                             limits=SimpleNamespace(max_monthly_usage_usd=5.0))  # fmt: skip
    client = SimpleNamespace(user=lambda: SimpleNamespace(limits=lambda: limits))
    assert apify_balance(client) == {"used_usd": 1.24, "limit_usd": 5.0, "left_usd": 3.76}
    p = plan(cfg, [{"id": "a"}, {"id": "b"}], apify_client=client)
    assert p["per_search_usd"] == 1.24 and p["total_usd"] == 2.48 and p["apify"]["left_usd"] == 3.76


def test_a_live_run_needs_yes(monkeypatch, capsys):
    monkeypatch.setattr("src.eval_live.apify_balance", lambda *a, **k: None)
    monkeypatch.setattr("src.eval_live.run_request", lambda *a, **k: pytest.fail("spent credit"))
    assert main(["run", "--only", "mewtwo_base"]) == 1
    assert "--yes" in capsys.readouterr().out
    assert main(["plan"]) == 0
