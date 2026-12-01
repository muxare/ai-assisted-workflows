"""Jev (TypeSafe System One) over plain HTTP, plus the offline mock. Shell: this module talks to the network.

Wire format, taken from typesafe-sdk 0.7.6:
  POST {base}/v1/systemone   Authorization: Bearer <key>
  {"state": ..., "model": "jev-latest", "questions": {name: {"type", "instructions", "criteria"}}}
  -> {"model", "usage", "answers": {name: {"type": "noul", "noul": p}
                                        | {"type": "choice", "choice", "confidence", "probabilities"}
                                        | {"type": "score", "score", "confidence", "legend", "probabilities"}}}
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from . import __version__

DEFAULT_BASE = "https://api.typesafe.ai"
PATH = "/v1/systemone"
RETRY_STATUS = {408, 429, 500, 502, 503, 504}
CUT = "\n... [middle of the unit cut to fit the decider's input] ...\n"


class DeciderError(Exception):
    pass


def fit_state(state: dict, max_chars: int) -> tuple[dict, bool]:
    """Cut the middle of `code` when the state is too long. Returns the state and whether it was cut."""
    size = len(json.dumps(state, ensure_ascii=False))
    code = state.get("code", "")
    if size <= max_chars or not isinstance(code, str):
        return state, False
    keep = max(400, len(code) - (size - max_chars) - len(CUT))
    head = code[: keep // 2]
    tail = code[len(code) - keep // 2:]
    return {**state, "code": head + CUT + tail}, True


def check_answers(answers, questions: dict) -> dict:
    """Every question must come back with an answer of its own type."""
    if not isinstance(answers, dict):
        raise DeciderError("response has no answers object")
    for name, question in questions.items():
        answer = answers.get(name)
        if not isinstance(answer, dict) or answer.get("type") != question["type"]:
            raise DeciderError(f"no {question['type']} answer for question {name!r}")
        needed = {"noul": ("noul",), "choice": ("choice", "probabilities"), "score": ("score",)}[question["type"]]
        for field in needed:
            if field not in answer:
                raise DeciderError(f"answer {name!r} lacks {field!r}")
    return answers


def ask(state: dict, questions: dict, *, key: str, cfg: dict, base_url: str = "", sleep=time.sleep) -> dict:
    """One System One request. Raises DeciderError; never returns a partial answer set."""
    body = json.dumps({"state": state, "model": cfg["model"], "questions": questions}, ensure_ascii=False).encode()
    request = urllib.request.Request(
        (base_url or DEFAULT_BASE).rstrip("/") + PATH,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {key}",
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": f"crossroads/{__version__}",
        },
    )
    last = "no attempt made"
    for attempt in range(cfg["retries"] + 1):
        if attempt:
            sleep(min(4.0, 0.5 * 2 ** attempt))
        try:
            with urllib.request.urlopen(request, timeout=cfg["timeout_s"]) as response:
                payload = json.loads(response.read().decode("utf-8"))
            return check_answers(payload.get("answers") if isinstance(payload, dict) else None, questions)
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")[:200]
            last = f"HTTP {error.code}: {detail}"
            if error.code not in RETRY_STATUS:
                break
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            last = f"connection failed: {getattr(error, 'reason', error)}"
        except (json.JSONDecodeError, UnicodeDecodeError):
            last = "response was not JSON"
            break
    raise DeciderError(f"Jev request failed ({last})")


def mock(questions: dict, scripted: dict | None = None) -> dict:
    """Deterministic stand-in for offline runs and tests. Scripted answers win, by question name."""
    answers: dict = {}
    for name, question in questions.items():
        if scripted and name in scripted:
            answers[name] = scripted[name]
        elif question["type"] == "noul":
            answers[name] = {"type": "noul", "noul": 0.2}
        elif question["type"] == "choice":
            labels = list(question["criteria"])
            rest = round(0.25 / max(1, len(labels) - 1), 3)
            margin = 0.75 - rest if len(labels) > 1 else 0.75
            answers[name] = {"type": "choice", "choice": labels[0], "confidence": round((0.75 + margin) / 2, 3),
                             "probabilities": {label: (0.75 if i == 0 else rest) for i, label in enumerate(labels)}}
        else:
            answers[name] = {"type": "score", "score": 2.0, "confidence": 0.6}
    return check_answers(answers, questions)
