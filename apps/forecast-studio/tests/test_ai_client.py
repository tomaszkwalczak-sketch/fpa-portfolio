"""The Claude connection (FS-50, FS-51): the real library against a small fake of the API on this machine. No database, no AI, no key.

The budget is replaced by a recorder here; the real limits are in test_ai_budget.py on a database."""

from __future__ import annotations

import contextlib
import json
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from pydantic import BaseModel

from app import ai_budget, ai_client, db
from app.ai_models import FEATURES, MODELS
from app.ai_verify import Fact, check

KEY = "sk-test-SENTINEL-must-never-appear"
SECRET_TEXT = "visitor words that must stay out of the logs"
SESSION = "11111111-2222-4333-8444-555555555555"


class Item(BaseModel):
    text: str
    facts: list[str]


class Reply(BaseModel):
    items: list[Item]


FACTS = {"eb_d": Fact("eb_d", "ebitda", ("€410K",), ("ebitda",), change=-1)}
RIGHT = {"items": [{"text": "EBITDA is €410K lower.", "facts": ["eb_d"]}]}
WRONG = {"items": [{"text": "EBITDA is €410K higher.", "facts": ["eb_d"]}]}


def number_check(reply: Reply):
    return check([(i.text, i.facts) for i in reply.items], FACTS)


def message(payload, stop="end_turn", usage=None):
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    return {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": "claude-sonnet-5-5",
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop,
        "stop_sequence": None,
        "usage": usage or {"input_tokens": 1000, "output_tokens": 100, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0},
    }


class FakeApi(BaseHTTPRequestHandler):
    script: list = []  # (status, body, seconds to wait) per request
    seen: list = []

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        FakeApi.seen.append({"path": self.path, "auth": self.headers.get("authorization"), "body": body})
        status, reply, wait = FakeApi.script.pop(0) if FakeApi.script else (200, message(RIGHT), 0)
        time.sleep(wait)
        data = json.dumps(reply).encode()
        with contextlib.suppress(OSError):  # the client has gone (the timeout test)
            self.send_response(status)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.send_header("request-id", "req_test")
            self.end_headers()
            self.wfile.write(data)

    def log_message(self, *args):
        pass


class Budget:
    def __init__(self):
        self.reserved, self.settled, self.refuse = [], [], {}

    def reserve(self, conn, session_id, network, feature, model, *, first):
        if len(self.reserved) in self.refuse:
            raise ai_budget.Refused(self.refuse[len(self.reserved)])
        self.reserved.append((feature.name, model.id, first))
        return len(self.reserved)

    def settle(self, conn, usage_id, tokens_in, tokens_out, cost):
        self.settled.append((usage_id, tokens_in, tokens_out, cost))


@pytest.fixture
def fake_api(monkeypatch):
    """The fake of the Claude API on this machine, with the key and the address the library reads."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeApi)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    FakeApi.script, FakeApi.seen = [], []
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    for feature in FEATURES:
        monkeypatch.delenv(f"AI_MODEL_{feature.upper()}", raising=False)
    ai_client._client = None
    yield
    ai_client._client = None
    server.shutdown()
    server.server_close()


@pytest.fixture
def api(fake_api, monkeypatch):
    """The same, with the budget (a database) replaced by a recorder."""
    budget = Budget()
    monkeypatch.setattr(ai_budget, "reserve", budget.reserve)
    monkeypatch.setattr(ai_budget, "settle", budget.settle)
    monkeypatch.setattr(db, "connection", lambda: contextlib.nullcontext())
    return budget


def ask(feature="commentary", user=SECRET_TEXT, **kwargs):
    kwargs.setdefault("check", number_check)
    kwargs.setdefault("session_id", SESSION)
    return ai_client.ask(feature, network="n", system="Write one sentence.", user=user, answer=Reply, **kwargs)


def reason(**kwargs) -> str:
    with pytest.raises(ai_client.Unavailable) as exc:
        ask(**kwargs)
    return exc.value.reason


def ai_lines(caplog) -> list[dict]:
    return [json.loads(r.message) for r in caplog.records if r.message.startswith('{"event": "ai"')]


def everything_logged(caplog) -> str:
    return "\n".join(f"{r.name} {r.getMessage()} {r.exc_text or ''}" for r in caplog.records)


# ----------------------------------------------------------------------------- a good call


def test_a_good_answer_is_returned_logged_and_priced(api, caplog):
    caplog.set_level(logging.DEBUG)
    logging.getLogger("anthropic").setLevel(logging.DEBUG)  # even if somebody switched the library's debug lines on
    assert ask().items[0].text == "EBITDA is €410K lower."
    [sent] = FakeApi.seen
    assert (sent["path"], sent["auth"]) == ("/v1/messages", f"Bearer {KEY}")  # the key travels in this header only
    assert KEY not in json.dumps(sent["body"])
    body = sent["body"]
    assert (body["model"], body["max_tokens"], body["thinking"]) == ("claude-sonnet-5-5", 900, {"type": "between_tools"})
    assert body["system"] == [{"type": "text", "text": "Write one sentence.", "cache_control": {"type": "ephemeral"}}]
    assert body["messages"] == [{"role": "user", "content": SECRET_TEXT}]
    assert body["output_config"]["format"]["type"] == "json_schema" and body["output_config"]["effort"] == "low"
    assert body["output_config"]["format"]["schema"]["additionalProperties"] is False
    assert "tools" not in body and "temperature" not in body
    cost = (1000 * 2 + 100 * 10) / 1_000_000
    assert api.reserved == [("commentary", "claude-sonnet-5-5", True)] and api.settled == [(1, 1000, 100, cost)]
    [line] = ai_lines(caplog)
    assert (line["feature"], line["model"], line["outcome"], line["inputTokens"], line["outputTokens"], line["costUsd"]) == (
        "commentary",
        "claude-sonnet-5-5",
        "ok",
        1000,
        100,
        cost,
    )
    logged = everything_logged(caplog)
    assert KEY not in logged and SECRET_TEXT not in logged and "€410K" not in logged


def test_cached_input_is_counted_and_priced_at_its_own_rates(api):
    usage = {"input_tokens": 100, "output_tokens": 10, "cache_creation_input_tokens": 200, "cache_read_input_tokens": 400}
    FakeApi.script = [(200, message(RIGHT, usage=usage), 0)]
    ask()
    assert api.settled == [(1, 700, 10, MODELS["claude-sonnet-5-5"].cost(100, 10, 200, 400))]


@pytest.mark.parametrize(
    "model, thinking",
    [("claude-opus-5-5", None), ("claude-haiku-5-5", {"type": "disabled"}), ("claude-sonnet-5-5", {"type": "between_tools"})],
)
def test_the_model_of_a_feature_can_be_changed(api, monkeypatch, model, thinking):
    monkeypatch.setenv("AI_MODEL_BRIDGE", model)
    ask("bridge")
    body = FakeApi.seen[0]["body"]
    assert (body["model"], body.get("thinking"), body["max_tokens"]) == (model, thinking, MODELS[model].max_tokens["bridge"])


def test_a_model_without_a_price_switches_the_feature_off(api, monkeypatch):
    monkeypatch.setenv("AI_MODEL_COMMENTARY", "claude-something-else")
    assert reason() == "off" and not FakeApi.seen and not api.reserved


def test_without_a_key_nothing_is_counted(api, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert reason() == "off" and not FakeApi.seen and not api.reserved


# ----------------------------------------------------------------------------- one retry, then the template


def test_a_wrong_answer_is_asked_for_once_more(api, caplog):
    caplog.set_level(logging.INFO)
    FakeApi.script = [(200, message(WRONG), 0), (200, message(RIGHT), 0)]
    assert ask().items[0].text == "EBITDA is €410K lower."
    second = FakeApi.seen[1]["body"]["messages"]
    assert len(second) == 1 and second[0]["role"] == "user"
    assert second[0]["content"].startswith(SECRET_TEXT) and "was rejected" in second[0]["content"] and '"higher"' in second[0]["content"]
    assert [r[2] for r in api.reserved] == [True, False] and len(api.settled) == 2
    assert [(line["attempt"], line["outcome"], line.get("problems")) for line in ai_lines(caplog)] == [
        (1, "rejected", ["direction"]),
        (2, "ok", None),
    ]


@pytest.mark.parametrize("bad", [WRONG, "not JSON at all", {"items": [{"text": "x"}]}])
def test_two_bad_answers_end_in_the_template(api, bad):
    FakeApi.script = [(200, message(bad), 0)] * 2
    assert reason() == "rejected" and len(FakeApi.seen) == 2


def test_a_cut_off_answer_is_not_used(api):
    FakeApi.script = [(200, message(RIGHT, stop="max_tokens"), 0)] * 2
    assert reason() == "rejected" and len(FakeApi.seen) == 2


def test_the_scenario_has_one_attempt(api):
    FakeApi.script = [(200, message(WRONG), 0)]
    assert reason(feature="scenario") == "rejected" and len(FakeApi.seen) == 1


def test_a_refusal_is_not_retried(api):
    FakeApi.script = [(200, message("", stop="refusal"), 0)]
    assert reason() == "refused" and len(FakeApi.seen) == 1 and len(api.settled) == 1


def test_no_money_for_the_retry_ends_in_the_template(api):
    api.refuse = {1: "resting"}
    FakeApi.script = [(200, message(WRONG), 0)]
    assert reason() == "rejected" and len(FakeApi.seen) == 1


@pytest.mark.parametrize("why", ["session_limit", "network_limit", "resting", "off"])
def test_a_limit_stops_the_call_before_it_is_made(api, why):
    api.refuse = {0: why}
    assert reason() == why and not FakeApi.seen


def test_a_request_that_is_too_large_is_never_sent(api):
    assert reason(user="x" * 20_000) == "too_long" and not FakeApi.seen and not api.reserved


# ----------------------------------------------------------------------------- the API fails


@pytest.mark.parametrize("status", [400, 401, 429, 500, 529])
def test_an_error_status_gives_the_template_without_a_second_try(api, caplog, status):
    caplog.set_level(logging.DEBUG)
    error = {"type": "error", "error": {"type": "api_error", "message": f"echo {KEY} {SECRET_TEXT}"}}
    FakeApi.script = [(status, error, 0)]
    assert reason() == "error" and len(FakeApi.seen) == 1
    assert api.settled == [(1, 0, 0, 0.0)]
    assert [(line["outcome"], line["status"]) for line in ai_lines(caplog)] == [("api_error", status)]
    logged = everything_logged(caplog)
    assert KEY not in logged and SECRET_TEXT not in logged  # even when the error body repeats them


def test_a_timeout_keeps_the_reserved_cost(api, monkeypatch):
    monkeypatch.setattr(ai_client, "TIMEOUT_SECONDS", 0.2)
    FakeApi.script = [(200, message(RIGHT), 1.0)]
    assert reason() == "error"
    assert len(api.reserved) == 1 and api.settled == []


def test_a_failed_usage_update_does_not_lose_the_answer(api, monkeypatch, caplog):
    caplog.set_level(logging.INFO)

    def broken(*args):
        raise RuntimeError("database gone")

    monkeypatch.setattr(ai_budget, "settle", broken)
    assert ask().items
    assert "settle_failed" in [line["outcome"] for line in ai_lines(caplog)]


# ----------------------------------------------------------------------------- the money


def test_the_worst_cost_of_a_day_stays_under_the_owners_month():
    """AiDailyBudgetUsd is 0.60 (V020); a call is only made when its worst cost still fits, so 31 days cost at most this."""
    assert 31 * 0.60 < 20
    sonnet = MODELS["claude-sonnet-5-5"]
    worst_run = max(sonnet.worst_cost(f) * f.attempts for f in FEATURES.values())
    assert 0.60 / worst_run >= 15  # at least this many runs a day, whatever visitors ask
