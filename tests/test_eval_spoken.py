"""The spoken live tests (src/eval_spoken.py): the script, the error rate on spoken numbers,
what the system understood against what each line expects, and a whole spoken test on the
web page, offline: a replayed scrape, a fake transcriber and a fake voice."""

import csv
import json

import pytest

from src.eval_live import LiveRecorder, eval_config, load_requests, score_run
from src.eval_spoken import Script, check, heard_wer, load_tests, moment, spoken_words
from src.graph import ChatSession, build_graph
from src.ui import BrowserChat, LiveBoard, PageVoice
from tests.test_live_search import RAW_FILE
from tests.test_pipeline_offline import FakeTCGdex
from tests.test_ui import TODAY, FakeDetails, FakeSynth, HeardTranscriber, LinkedReplay


def test_spoken_numbers_count_as_the_digits_whisper_writes():
    assert spoken_words("I'll pay up to four fifty.") == ["i", "ll", "pay", "up", "to", "450"]
    assert spoken_words("the one fifty-one set") == ["the", "151", "set"]
    assert spoken_words("under twenty-two hundred dollars") == ["under", "2200"]
    assert spoken_words("two hundred and fifty bucks") == ["250"]
    assert spoken_words("Pokémon V-Max") == ["pokemon", "vmax"]
    assert heard_wer("Budget is twelve hundred dollars.", "Budget is $1,200.") == 0.0
    assert (
        heard_wer("Actually, let's make it sixty.", "Actually let's make it 16.") == 0.1667
    )  # 1 of 6


def test_what_it_understood_against_what_a_line_expects():
    got = {"state": "CONFIRM", "card": "Charizard ex", "set": "151", "budget": 40.0,
           "condition": None}  # fmt: skip
    want = {"state": "CONFIRM", "card": "Charizard EX", "set": "151", "budget": 40}
    assert check(want, got) == {"state": True, "card": True, "set": True, "budget": True}
    got = {"set": "Base", "budget": 45, "condition": None}
    want = {"set": "Base Set", "budget": 60, "condition": "NM"}
    assert check(want, got) == {"set": True, "budget": False, "condition": False}


def test_the_script_follows_the_conversation():
    tests = [{"id": "t", "request": "r", "tests": "a change", "lines": [
        {"when": "start", "say": "A", "expect": {}},
        {"when": "read-back", "say": "B", "expect": {}}]}]  # fmt: skip
    s = Script(tests, [{"id": "r", "say": ["Base Set Mewtwo under $60"]}])
    assert moment("smalltalk", False) == "start" and moment("confirm", True) == "read-back"
    assert moment("clarify", False) == "question" and moment("request", True) == "results"
    assert s.status("start")["say"] == "A" and s.status("start")["hint"] is None
    assert s.take("start")["n"] == 1
    assert s.status("question")["hint"]  # it asked something the script doesn't cover
    assert s.take("question") is None  # so that turn is the person's own words
    s.own_next = True
    assert s.take("read-back") is None and not s.own_next  # asked for: one turn, own words
    assert s.take("read-back")["say"] == "B" and s.finished
    assert s.request()["voice_test"] == "t" and s.request()["say"] == ["Base Set Mewtwo under $60"]
    s.next_test()
    assert s.test is None and s.status("start") == {"done": True, "total": 1}


def test_the_ten_spoken_tests_are_well_formed(cfg):
    tests = load_tests(cfg)
    requests = {r["id"] for r in load_requests(cfg)}
    assert len(tests) == 10 and {t["request"] for t in tests} == requests
    searched: list[str] = []
    for t in tests:
        lines = t["lines"]
        assert lines[0]["when"] == "start"
        assert all(x["when"] in ("start", "question", "read-back", "results") for x in lines)
        assert [x["expect"].get("search") for x in lines].count("new") == 1  # one new scrape
        for x in lines:
            if x["expect"].get("search") == "reused" and x["expect"]["card"] not in (
                lines[1]["expect"].get("card"), lines[0]["expect"].get("card")):  # fmt: skip
                assert x["expect"]["card"] in searched  # another test's search: no new scrape
        searched.append(next(x["expect"]["card"] for x in lines
                             if x["expect"].get("search") == "new"))  # fmt: skip
    assert load_tests(cfg, "lugia_alt")[0]["id"] == "lugia_alt"
    with pytest.raises(SystemExit):
        load_tests(cfg, "nope")


@pytest.fixture
def spoken(cfg, llm, data, memory, tmp_path):
    """The page with two spoken tests, a replayed scrape and a fake transcriber."""
    cfg["ui"]["card_cache"] = str(tmp_path / "cards")
    cfg["voice"]["clip_cache"] = str(tmp_path / "clips")
    cfg["dialogue"]["confirm"] = cfg["dialogue"]["greet"] = True
    cfg["merchant"]["live_listings"] = str(tmp_path / "live_listings.json")
    for key in ("prices", "tcgdex_sets"):
        cfg["data"][key] = str(tmp_path / f"{key}.json")
    le = cfg["live_eval"]
    le["labels_dir"], le["voice_audio_dir"] = str(tmp_path / "labels"), str(tmp_path / "voice")
    tests = [
        {"id": "charizard", "request": "charizard_base", "tests": "a lower budget after",
         "lines": [
             {"when": "start", "say": "Base Set Charizard under four hundred dollars.",
              "expect": {"state": "CONFIRM", "card": "Charizard", "set": "Base Set",
                         "budget": 400}},
             {"when": "read-back", "say": "Yes.", "expect": {"state": "DONE", "search": "new"}},
             {"when": "results", "say": "What about under three hundred?", "change": "budget",
              "expect": {"state": "CONFIRM", "card": "Charizard", "budget": 300}},
             {"when": "read-back", "say": "Yes.",
              "expect": {"state": "DONE", "search": "reused", "budget": 300}}]},
        {"id": "mewtwo", "request": "mewtwo_base", "tests": "a plain search",
         "lines": [{"when": "start", "say": "Base Set Mewtwo under $50.",
                    "expect": {"state": "CONFIRM", "card": "Mewtwo"}}]},
    ]  # fmt: skip
    c = eval_config(cfg, replay=RAW_FILE)
    from src.agents.merchant import make_searching_node
    from src.pipeline import PriceBook

    scraper = LinkedReplay(RAW_FILE)
    node = make_searching_node(data, c, live=True, llm=llm, scraper=scraper,
                               pricebook=PriceBook(c, {}, client=FakeTCGdex()))  # fmt: skip
    app = build_graph(c, memory=memory, llm=llm, data=data, searching_node=node)
    heard = HeardTranscriber("Base Set Charizard under $400.", "Yes.",
                             "What about under 300?", "Yes.", "Base Set Mewtwo under $50.")  # fmt: skip
    voice = PageVoice(c, transcriber=heard, synth=FakeSynth())
    rec = LiveRecorder(c, llm, data, via="web page", replay=RAW_FILE, out_root=tmp_path / "runs")
    script = Script(tests, load_requests(c))
    chat = BrowserChat(ChatSession(app, "voice-test-charizard", c, llm=llm),
                       LiveBoard(c, data, FakeDetails(), today=TODAY), voice, rec, script)  # fmt: skip
    chat.start()
    return chat, scraper, tmp_path, c


def say(chat, audio=b"webm-bytes"):
    chat.spoken(audio, "audio/webm;codecs=opus", seconds=1.4)


def test_a_spoken_test_is_one_run_with_how_it_heard_understood_and_answered(spoken):
    chat, scraper, tmp, cfg = spoken
    for _ in range(4):
        say(chat)
        chat.timing({"upload_ms": 120, "transcript_ms": 900, "first_sound_ms": 1500,
                     "reply_text_ms": 2400, "reply_audio_ms": 3100, "reply_end_ms": 7000,
                     "interrupted": False})  # fmt: skip
    assert chat.script.finished and not (tmp / "runs").exists()  # it waits for New chat
    status = [e for e in chat.board.since(0) if e["kind"] == "script"][-1]
    assert status["say"] is None and "New chat" in status["hint"]
    assert chat.new_chat() == (True, "ok")
    runs = list((tmp / "runs").glob("*_charizard_base"))
    assert len(runs) == 1 and scraper.calls == 1  # the lower budget re-ranked the same scrape
    out = runs[0]
    run = json.loads((out / "run.json").read_text())
    assert run["request"]["voice_test"] == "charizard" and run["request"]["id"] == "charizard_base"
    assert [s["reused_scrape"] for s in run["searches"]] == [False, True]
    assert run["searches"][0]["label_sheets"] and run["searches"][1]["label_sheets"] is None
    v = run["voice"]
    assert (v["spoken"], v["scripted"], v["own_words"]) == (4, 4, 0)
    assert v["lines_understood"] == "4/4" and v["changes_handled"] == "1/1"
    assert v["stt"] == {"fake": 4} and v["wait_s"]["reply_audio_no_search"] == 3.1
    turns = json.loads((out / "voice.json").read_text())["turns"]
    assert turns[0]["said"] == "Base Set Charizard under four hundred dollars."
    assert turns[0]["wer"] == 0.0 and turns[2]["wer"] == 0.0  # "three hundred" heard as "300"
    assert turns[2]["understood"]["card"] == "Charizard" and turns[3]["searched"] == "reused"
    audio = sorted((tmp / "voice" / out.name).iterdir())
    assert [a.name for a in audio] == [f"turn_0{i}.webm" for i in range(1, 5)]
    assert not any("facebook.com" in p.read_text() for p in out.iterdir() if p.is_file())
    sheet = tmp / "labels" / f"{out.name}_turns.csv"
    rows = sheet.read_text().splitlines()
    assert rows[0] == "turn,line_to_say,heard,reply,what_i_said,reply_ok,note" and len(rows) == 5
    # the person checks the turns: they said "four hundred bucks"; the third reply was wrong
    with open(sheet, newline="") as f:
        filled = list(csv.DictReader(f))
    filled[0]["what_i_said"] = "Base Set Charizard under four hundred bucks."
    for r in filled:
        r["reply_ok"] = "no" if r["turn"] == "3" else "yes"
    with open(sheet, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(filled[0]))
        w.writeheader()
        w.writerows(filled)
    score = score_run(out, cfg)
    assert score["voice"]["reply_ok"] == "3/4" and score["voice"]["sheet_filled"]
    assert (out / "turns_checked.csv").exists() and "## By voice" in (out / "score.md").read_text()
    # the next test starts with a new buyer: a new session, nothing carried over
    assert chat.chat.session_id == "voice-test-mewtwo" and chat.script.test["id"] == "mewtwo"
    events = chat.board.since(0)
    status = [e for e in events if e["kind"] == "script"][-1]
    assert (status["n"], status["test"], status["say"]) == (
        2,
        "mewtwo",
        "Base Set Mewtwo under $50.",
    )
    assert all(isinstance(e["id"], int) for e in events)  # the page orders events by id


def test_turns_in_own_words_and_ending_a_test_early(spoken):
    chat, _, tmp, _ = spoken
    assert chat.script_action("own") == (True, "ok")
    say(chat)  # said in their own words: not the line, which stays next
    assert chat.script.j == 0
    assert chat.new_chat() == (True, "ok")  # before the script's end: the test ended early
    run = json.loads(next((tmp / "runs").glob("*_charizard_base")).joinpath("run.json").read_text())
    assert run["outcome"] == "ended early" and run["voice"]["own_words"] == 1
    assert chat.script.test["id"] == "mewtwo" and chat.chat.session_id == "voice-test-mewtwo"
    assert chat.script_action("end")[0] is False  # New chat does that now
    chat.new_chat()  # the last test, with nothing said: nothing saved
    assert len([d for d in (tmp / "runs").iterdir() if d.is_dir()]) == 1  # still the one run
    assert chat.script.test is None and chat.script_action("own")[0] is False


def test_a_failed_turn_leaves_the_line_to_say_again(spoken, monkeypatch):
    from src.llm import LLMError

    chat = spoken[0]

    def fail(*a, **k):
        raise LLMError("quota")

    monkeypatch.setattr(chat.chat, "send", fail)
    say(chat)
    assert chat.script.j == 0  # the line is still next
    assert [e for e in chat.board.since(0) if e["kind"] == "error"][-1][
        "text"
    ] == "LLM error: quota"
