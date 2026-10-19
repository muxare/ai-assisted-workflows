"""GitHub Actions I/O: work dir, step outputs, step summary."""
from __future__ import annotations

import json
import os
import uuid
from pathlib import Path


def work_dir() -> Path:
    p = Path(os.environ.get("AI_WORK", ".ai-work"))
    p.mkdir(parents=True, exist_ok=True)
    return p


def save(name: str, data) -> None:
    (work_dir() / name).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def load(name: str):
    return json.loads((work_dir() / name).read_text(encoding="utf-8"))


def set_outputs(**values) -> None:
    chunks = []
    for k, v in values.items():
        v = str(v)
        if "\n" in v:
            delim = f"EOF_{uuid.uuid4().hex}"
            chunks.append(f"{k}<<{delim}\n{v}\n{delim}")
        else:
            chunks.append(f"{k}={v}")
    text = "\n".join(chunks) + "\n"
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text)
    print(text, end="")


def summary(markdown: str) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(markdown + "\n")
    else:
        print(markdown)
