"""The shared LLM client: model routing, the quota fallback, and schemas Gemini accepts."""

from types import SimpleNamespace

import pytest
from google import genai
from google.genai import _transformers

from src.agents.consumer import IntentExtraction
from src.agents.merchant import FlagChecks
from src.llm import LLM, LLMError, OutOfCredit, gemini_client, make_llm, provider_for
from src.pipeline import ExtractionBatch


def test_provider_and_model_choice(cfg, monkeypatch):
    assert provider_for("gemini-3.8-flash") == "gemini"
    assert provider_for("openai/gpt-oss-20b") == "groq"
    assert provider_for("rules") == "offline"
    monkeypatch.delenv("AGENTIC_LLM")
    llm = make_llm(cfg)
    assert llm.model == cfg["models"]["primary"] and llm.fallback.model == "gemini-3.5-flash-lite"
    monkeypatch.setenv("AGENTIC_LLM", "small")
    assert make_llm(cfg).provider == "groq"


@pytest.mark.parametrize("vertex", [False, True])
@pytest.mark.parametrize("schema", [IntentExtraction, ExtractionBatch, FlagChecks])
def test_structured_output_schemas_convert_for_gemini(schema, vertex):
    """Gemini's schema subset (AI Studio's and Vertex AI's) has no exclusiveMinimum
    (Field(gt=...)) and no extra keys."""
    api = genai.Client(api_key="not-used", vertexai=vertex)._api_client
    assert _transformers.t_schema(api, schema) is not None


class QuotaLLM(LLM):
    def _with_retries(self, system, prompt, schema):
        raise LLMError(f"{self.model}: rate limit or daily quota reached")


def test_quota_exhaustion_moves_to_the_fallback(tmp_path):
    backup = QuotaLLM(model="rules", cache_dir=None)
    backup.provider = "offline"  # answers from the offline handlers
    main = QuotaLLM(model="gemini-3.8-flash", cache_dir=str(tmp_path), fallback=backup)
    out = main.json(tag="intent", system="", prompt="<request>Mewtwo under $50</request>",
                    schema=IntentExtraction)  # fmt: skip
    assert out.budget == 50.0 and backup.calls and not main.calls


class Spent(Exception):
    """What google-genai raises when the project's prepaid credit is gone."""

    code = 402

    def __str__(self):
        return "402 RESOURCE_EXHAUSTED. Your prepayment credits are depleted."


class SpentLLM(LLM):
    tries = 0

    def _gemini(self, system, prompt, schema):
        SpentLLM.tries += 1
        raise Spent()


def test_out_of_credit_fails_at_once_without_the_same_key_fallback(tmp_path, monkeypatch):
    """A 402 isn't retried (no backoff wait) and doesn't move to another Gemini model."""
    monkeypatch.setattr("src.llm.time.sleep", lambda s: pytest.fail("retried a 402"))
    backup = SpentLLM(model="gemini-3.5-flash-lite", cache_dir=None)
    main = SpentLLM(model="gemini-3.8-flash", cache_dir=str(tmp_path), fallback=backup)
    with pytest.raises(OutOfCredit, match="out of prepaid credit.*AGENTIC_LLM=judge"):
        main.text(tag="ping", system="", prompt="hi")
    assert SpentLLM.tries == 1


def test_out_of_credit_moves_to_a_fallback_on_another_provider(tmp_path):
    backup = QuotaLLM(model="rules", cache_dir=None)
    backup.provider = "offline"
    main = SpentLLM(model="gemini-3.8-flash", cache_dir=str(tmp_path), fallback=backup)
    out = main.json(tag="intent", system="", prompt="<request>Mewtwo under $50</request>",
                    schema=IntentExtraction)  # fmt: skip
    assert out.budget == 50.0 and backup.calls


# ---------------------------------------------------------------------------- OpenRouter
class FakeResponse:
    def __init__(self, status: int, data: dict):
        self.status_code, self._data, self.text = status, data, str(data)

    def json(self):
        return self._data


def openrouter_reply(content: str, cost: float = 0.00042) -> FakeResponse:
    usage = {"prompt_tokens": 120, "completion_tokens": 30, "cost": cost}
    return FakeResponse(200, {"choices": [{"message": {"content": content}}], "usage": usage})


def test_openrouter_request_and_reply(cfg, monkeypatch):
    """The model id without the prefix, the pinned host, a JSON Schema with nested models written
    out, the reasoning effort; the reply's JSON (fenced or not), tokens and billed cost."""
    sent = {}

    def post(url, headers, json, timeout):
        sent.update(url=url, headers=headers, body=json)
        return openrouter_reply('```json\n{"cards": []}\n```')

    monkeypatch.setattr("httpx.post", post)
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    llm = make_llm(cfg, "deepseek")
    llm._cache = None
    out = llm.json(tag="extract", system="s", prompt="p", schema=ExtractionBatch)
    assert out.cards == []
    body = sent["body"]
    assert body["model"] == "deepseek/deepseek-v4.1-flash-1017"
    assert body["provider"] == {"require_parameters": True, "order": ["deepseek"],
                                "allow_fallbacks": False}  # fmt: skip
    assert body["reasoning"] == {"effort": "low"} and body["usage"] == {"include": True}
    schema = body["response_format"]["json_schema"]["schema"]
    assert "$defs" not in schema and "$ref" not in str(schema)
    assert sent["headers"]["Authorization"] == "Bearer sk-or-test"
    u = llm.usage()
    assert (u["prompt_tokens"], u["completion_tokens"], u["reported_cost_usd"]) == (
        120,
        30,
        0.00042,
    )


def test_openrouter_out_of_credit_says_where_to_top_up(cfg, monkeypatch):
    reply = FakeResponse(402, {"error": {"code": 402, "message": "Insufficient credits"}})
    monkeypatch.setattr("httpx.post", lambda *a, **k: reply)
    monkeypatch.setattr("src.llm.time.sleep", lambda s: pytest.fail("retried a 402"))
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    llm = make_llm(cfg, "deepseek")
    llm._cache = None
    with pytest.raises(OutOfCredit, match="openrouter.ai/settings/credits"):
        llm.text(tag="ping", system="", prompt="hi")


def test_openrouter_rate_limit_is_retried(cfg, monkeypatch):
    replies = [FakeResponse(429, {"error": {"code": 429, "message": "slow down"}}),
               openrouter_reply("ok")]  # fmt: skip
    monkeypatch.setattr("httpx.post", lambda *a, **k: replies.pop(0))
    monkeypatch.setattr("src.llm.time.sleep", lambda s: None)
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    llm = make_llm(cfg, "deepseek")
    llm._cache = None
    assert llm.text(tag="ping", system="", prompt="hi") == "ok" and not replies


def test_gemini_through_openrouter(cfg, monkeypatch):
    """llm.via: openrouter moves the Gemini models onto OpenRouter (pinned to Google AI Studio);
    Groq models stay on Groq."""
    monkeypatch.setenv("AGENTIC_VIA", "openrouter")
    llm = make_llm(cfg, "flash")
    assert llm.model == "openrouter:google/gemini-3.8-flash" and llm.provider == "openrouter"
    assert llm.route["order"] == ["google-ai-studio"]
    assert make_llm(cfg, "small").provider == "groq"
    assert provider_for("openrouter:google/gemma-4-31b-it:free") == "openrouter"


def test_gemini_on_vertex(cfg, monkeypatch):
    """llm.via: vertex keeps the Gemini model ids and runs them on Vertex AI (billed to the Cloud
    account, so Cloud credit pays); Groq models stay on Groq; the cache keeps the two apart."""
    monkeypatch.setenv("AGENTIC_VIA", "vertex")
    llm = make_llm(cfg, "flash")
    assert llm.model == "gemini-3.8-flash" and llm.provider == "gemini" and llm.vertex
    assert llm.fallback.vertex and llm.label == "gemini-3.8-flash · Google · on Vertex AI"
    assert not make_llm(cfg, "small").vertex
    direct = LLM(model="gemini-3.8-flash", cache_dir=None)
    assert direct._key("s", "p", None) != llm._key("s", "p", None)
    monkeypatch.setenv("AGENTIC_VIA", "vertexai")
    with pytest.raises(LLMError, match="must be one of direct, vertex, openrouter"):
        make_llm(cfg, "flash")


def test_vertex_key_client_and_who_answered(cfg, monkeypatch):
    """VERTEX_API_KEY gives a Vertex AI client; a reply is logged as answered on Vertex AI, with
    thinking tokens counted as output."""
    monkeypatch.setattr("src.llm.env", lambda name: {"VERTEX_API_KEY": "AQ.test"}.get(name))
    api = gemini_client(vertex=True)._api_client
    assert api.vertexai and "aiplatform.googleapis.com" in api._http_options.base_url
    api = gemini_client(True, "my-project", "global")._api_client  # Gemini 4: global only
    assert (api.project, api.location) == ("my-project", "global")
    sent = {}

    def generate_content(model, contents, config):
        sent.update(model=model, contents=contents)
        meta = SimpleNamespace(prompt_token_count=10, candidates_token_count=3,
                               thoughts_token_count=2)  # fmt: skip
        return SimpleNamespace(text="ok", parsed=None, usage_metadata=meta)

    monkeypatch.setenv("AGENTIC_VIA", "vertex")
    llm = make_llm(cfg, "flash")
    assert (llm.vertex_project, llm.vertex_location) == (cfg["vertex"]["project"], "global")
    llm._cache = None
    llm._client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    assert llm.text(tag="ping", system="", prompt="hi") == "ok"
    assert sent == {"model": "gemini-3.8-flash", "contents": "hi"}
    assert llm.answered_by() == ["gemini-3.8-flash on Vertex AI"]
    assert (llm.usage()["prompt_tokens"], llm.usage()["completion_tokens"]) == (10, 5)
    monkeypatch.setattr("src.llm.env", lambda name: None)
    with pytest.raises(LLMError, match="VERTEX_API_KEY is missing"):
        gemini_client(vertex=True)


def test_missing_openrouter_key(cfg, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr("src.llm.env", lambda name: None)
    llm = make_llm(cfg, "deepseek")
    llm._cache = None
    with pytest.raises(LLMError, match="OPENROUTER_API_KEY is missing"):
        llm.text(tag="ping", system="", prompt="hi")


def test_who_answered_is_named(cfg, monkeypatch):
    """The page and the results say which model and host answered, not only what was asked."""
    from src.llm import model_label

    assert model_label("openrouter:deepseek/deepseek-v4.1-flash-1017", {"order": ["deepseek"]}) == (
        "deepseek-v4.1-flash-1017 · DeepSeek · via OpenRouter, host deepseek"
    )
    assert model_label("gemini-3.8-flash") == "gemini-3.8-flash · Google · direct"
    assert model_label("openai/gpt-oss-120b") == "gpt-oss-120b · OpenAI · on Groq"
    reply = openrouter_reply("ok")
    reply._data.update(model="deepseek/deepseek-v4.1-flash-1017", provider="DeepSeek")
    monkeypatch.setattr("httpx.post", lambda *a, **k: reply)
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    llm = make_llm(cfg, "deepseek")
    llm._cache = None
    mark = llm.mark()
    llm.text(tag="ping", system="", prompt="hi")
    llm.text(tag="ping", system="", prompt="again")
    assert llm.answered_by(mark) == ["deepseek/deepseek-v4.1-flash-1017 on DeepSeek"]
    assert llm.answered_by(llm.mark()) == []  # nothing since


class Fixed(LLM):
    def _with_retries(self, system, prompt, schema):
        return "hi", (3, 1)


def test_every_call_reaches_on_call_cached_ones_too(tmp_path):
    """The live evaluation keeps each call through LLM.on_call."""
    seen = []
    llm = Fixed(model="gemini-3.8-flash", cache_dir=str(tmp_path))
    llm.on_call = lambda log, system, prompt, out: seen.append((log.cached, log.prompt_tokens, out))
    llm.text(tag="ping", system="s", prompt="p")
    llm.text(tag="ping", system="s", prompt="p")
    assert seen == [(False, 3, "hi"), (True, 0, "hi")]
