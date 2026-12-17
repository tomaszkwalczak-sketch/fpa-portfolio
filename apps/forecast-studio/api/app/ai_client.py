"""The one place that calls Claude (FORECAST_STUDIO.md section 6).

`ask()` takes a fixed system prompt, the data of one request and the shape the answer must have, and gives back an answer that has
that shape and passed the caller's check, or raises `Unavailable` with a reason. The caller then shows the text written by code.

  * No tools, no web access. Structured JSON output.
  * Visitor text goes in the user message as delimited data, never into the system prompt.
  * Every call has its worst cost reserved first (app/ai_budget.py) and its real tokens and cost logged after.
  * No automatic retries by the library (a retried call could be billed twice) and no second model on a refusal.
  * The key is read from the environment (in Azure a Key Vault reference) and handed to the library only. Nothing here logs a
    prompt, an answer, an exception message or a header.
"""

from __future__ import annotations

import json
import logging
import math
import threading
import time
from collections.abc import Callable, Sequence

from pydantic import BaseModel, ValidationError

from . import ai_budget, db, settings
from .ai_models import FEATURES, Feature, Model, model_for
from .ai_verify import Problem

log = logging.getLogger("forecast-api")

TIMEOUT_SECONDS = 30.0
CHARS_PER_TOKEN = 2  # deliberately low: JSON and figures take more tokens than prose
OVERHEAD_TOKENS = 600  # what the API adds around a request with a required shape
FEEDBACK_CHARS = 1500  # room kept for the second attempt's list of problems

MESSAGES = {
    "off": "AI is switched off at the moment.",
    "session_limit": "You have used your AI runs for this hour.",
    "network_limit": "Your network has used today's AI runs.",
    "resting": "AI is resting for today.",
    "too_long": "That request is too large for the AI.",
    "refused": "The AI declined this request.",
    "rejected": "The AI's answer did not pass the checks.",
    "error": "The AI could not be reached.",
}


class Unavailable(Exception):
    def __init__(self, reason: str):
        super().__init__(MESSAGES[reason])
        self.reason, self.message = reason, MESSAGES[reason]


_client = None
_client_key: str | None = None
_client_lock = threading.Lock()


def client():
    """The library's client, made when first needed (importing it costs start-up time the cold start does not have)."""
    global _client, _client_key
    key = settings.anthropic_api_key()
    if not key:
        raise Unavailable("off")
    with _client_lock:
        if _client is None or _client_key != key:
            import anthropic  # noqa: PLC0415

            for name in ("anthropic", "httpx", "httpx2", "httpcore", "httpcore2"):  # their debug lines can hold request bodies
                logging.getLogger(name).setLevel(logging.WARNING)
            _client, _client_key = anthropic.Anthropic(api_key=key, max_retries=0, timeout=TIMEOUT_SECONDS), key
    return _client


def _log(**fields) -> None:
    log.info(json.dumps({"event": "ai", **fields}))


def _estimated_tokens(*parts: str) -> int:
    return math.ceil(sum(len(p) for p in parts) / CHARS_PER_TOKEN) + OVERHEAD_TOKENS


def _feedback(user: str, problems: Sequence[Problem]) -> str:
    lines = "\n".join(f"- {p.message[:200]}" for p in problems[:6])
    return f"{user}\n\nYour previous answer was rejected. Write it again and correct this:\n{lines}"[: len(user) + FEEDBACK_CHARS]


def _call(model: Model, feature: Feature, system: str, user: str, schema: dict):
    request = {
        "model": model.id,
        "max_tokens": model.max_tokens[feature.name],
        "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        "messages": [{"role": "user", "content": user}],
        "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": schema}},
    }
    if model.thinking:
        request["thinking"] = model.thinking
    return client().messages.create(**request)


def _used(model: Model, usage) -> tuple[int, int, float]:
    """(all input tokens, output tokens, cost)."""
    plain = usage.input_tokens or 0
    written = getattr(usage, "cache_creation_input_tokens", 0) or 0
    read = getattr(usage, "cache_read_input_tokens", 0) or 0
    out = usage.output_tokens or 0
    return plain + written + read, out, model.cost(plain, out, written, read)


def ask[Answer: BaseModel](
    feature_name: str,
    *,
    session_id: str,
    network: str,
    system: str,
    user: str,
    answer: type[Answer],
    check: Callable[[Answer], Sequence[Problem]] | None = None,
) -> Answer:
    feature, model = FEATURES[feature_name], model_for(feature_name)
    if model is None:
        _log(feature=feature_name, outcome="unknown_model")
        raise Unavailable("off")
    client()  # no key: "off", before anything is counted
    import anthropic  # noqa: PLC0415

    schema = anthropic.transform_schema(answer)
    room = "x" * (FEEDBACK_CHARS if feature.attempts > 1 else 0)
    if _estimated_tokens(system, user, json.dumps(schema), room) > feature.max_input_tokens:
        _log(feature=feature_name, outcome="too_long")
        raise Unavailable("too_long")

    problems: Sequence[Problem] = ()
    for attempt in range(1, feature.attempts + 1):
        try:
            with db.connection() as conn:  # committed on leaving, before the call: the reservation is visible to everyone
                usage_id = ai_budget.reserve(conn, session_id, network, feature, model, first=attempt == 1)
        except ai_budget.Refused as exc:
            if attempt == 1:
                raise Unavailable(exc.reason) from exc
            break  # no money left for a second try
        started = time.perf_counter()
        try:
            response = _call(model, feature, system, _feedback(user, problems) if problems else user, schema)
        except anthropic.APIStatusError as exc:  # an error status is not billed
            _settle(usage_id, 0, 0, 0.0)
            _log(feature=feature_name, model=model.id, attempt=attempt, outcome="api_error", status=exc.status_code)
            raise Unavailable("error") from exc
        except Exception as exc:  # noqa: BLE001  (a timeout or a lost connection may still be billed: the reservation stays)
            _log(feature=feature_name, model=model.id, attempt=attempt, outcome="no_answer", error=type(exc).__name__)
            raise Unavailable("error") from exc

        tokens_in, tokens_out, cost = _used(model, response.usage)
        _settle(usage_id, tokens_in, tokens_out, cost)
        result, problems, outcome = None, (), "ok"
        if response.stop_reason == "refusal":
            outcome = "refused"
        elif response.stop_reason == "max_tokens":
            outcome, problems = "rejected", [Problem("too_long", "Answer more briefly: the previous answer was cut off.")]
        else:
            try:
                result = answer.model_validate_json("".join(b.text for b in response.content if b.type == "text"))
                problems = list(check(result)) if check else []
            except ValidationError:
                problems = [Problem("shape", "Answer with the required JSON shape only.")]
            outcome = "rejected" if problems else "ok"
        _log(
            feature=feature_name,
            model=model.id,
            attempt=attempt,
            outcome=outcome,
            inputTokens=tokens_in,
            outputTokens=tokens_out,
            costUsd=round(cost, 6),
            ms=round((time.perf_counter() - started) * 1000),
            problems=sorted({p.code for p in problems}) or None,
        )
        if outcome == "ok":
            return result
        if outcome == "refused":
            raise Unavailable("refused")
    raise Unavailable("rejected")


def _settle(usage_id: int, tokens_in: int, tokens_out: int, cost: float) -> None:
    try:
        with db.connection() as conn:
            ai_budget.settle(conn, usage_id, tokens_in, tokens_out, cost)
    except Exception as exc:  # noqa: BLE001  (the reservation, a higher figure, stays; the answer is not lost for that)
        _log(outcome="settle_failed", error=type(exc).__name__)
