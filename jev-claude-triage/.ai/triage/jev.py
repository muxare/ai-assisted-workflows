"""Thin client for TypeSafe's Jev (System One) API, plus a deterministic mock for tests and dry runs.

Request:  {"model", "state", "questions": {key: {"type": choice|score|noul, "instructions", "criteria"}}}
Response: {"answers": {key: {"choice", "confidence", "probabilities"} | {"score", ...} | {"noul"}}}

Set JEV_MOCK=1 for default mock answers, or JEV_MOCK=<file.json> to override answers per question key.
Set JEV_TRACE=<file.jsonl> to log every request and answer.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request

API_URL = os.environ.get("JEV_API_URL", "https://api.typesafe.ai/v1/systemone")
RETRY_CODES = {429, 500, 502, 503, 504}


class JevError(RuntimeError):
    pass


def qkey(prefix: str, entry_id: str) -> str:
    """Question keys stay [a-z0-9_]; entry ids may contain dashes."""
    return f"{prefix}_{re.sub(r'[^0-9a-zA-Z]', '_', entry_id)}"


def ask(state: dict, questions: dict, model: str = "jev-latest", retries: int = 3) -> dict:
    answers = _ask(state, questions, model, retries)
    trace = os.environ.get("JEV_TRACE")
    if trace:  # one JSON line per call: exactly what Jev saw and said
        with open(trace, "a", encoding="utf-8") as f:
            f.write(json.dumps({"mock": bool(os.environ.get("JEV_MOCK")), "state": state,
                                "questions": questions, "answers": answers}, ensure_ascii=False) + "\n")
    return answers


def _ask(state: dict, questions: dict, model: str, retries: int) -> dict:
    mock = os.environ.get("JEV_MOCK")
    if mock:
        return mock_answers(questions, _overrides(mock))
    key = os.environ.get("TYPESAFE_API_KEY")
    if not key:
        raise JevError("TYPESAFE_API_KEY is not set")
    body = json.dumps({"model": model, "state": state, "questions": questions}).encode()
    req = urllib.request.Request(API_URL, data=body, headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    last: Exception | None = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                answers = json.load(resp)["answers"]
            missing = set(questions) - set(answers)
            if missing:
                raise JevError(f"Jev answered without keys: {sorted(missing)}")
            return answers
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in RETRY_CODES:
                raise JevError(f"Jev HTTP {e.code}: {e.read()[:300]!r}") from e
        except (urllib.error.URLError, TimeoutError) as e:
            last = e
        time.sleep(2 ** attempt)
    raise JevError(f"Jev unreachable after {retries} attempts: {last}")


def _overrides(mock: str) -> dict:
    if mock in ("1", "true", "yes"):
        return {}
    with open(mock, encoding="utf-8") as f:
        return json.load(f)


def mock_answers(questions: dict, overrides: dict | None = None) -> dict:
    """Deterministic answers: noul 0.8, first choice option at 0.7, middle score."""
    overrides = overrides or {}
    out = {}
    for k, q in questions.items():
        if k in overrides:
            out[k] = overrides[k]
        elif q["type"] == "noul":
            out[k] = {"type": "noul", "noul": 0.8}
        elif q["type"] == "choice":
            opts = list(q["criteria"])
            probs = {o: 0.0 for o in opts}
            probs[opts[0]] = 0.7
            if len(opts) > 1:
                probs[opts[1]] = 0.2
            rest = [o for o in opts[2:]]
            for o in rest:
                probs[o] = round(0.1 / len(rest), 4)
            if not rest and len(opts) > 1:
                probs[opts[1]] = 0.3
            out[k] = {"type": "choice", "choice": opts[0], "confidence": 0.8, "probabilities": probs}
        else:  # score
            n = len(q["criteria"])
            out[k] = {"type": "score", "score": (n - 1) / 2, "confidence": 0.7}
    return out
