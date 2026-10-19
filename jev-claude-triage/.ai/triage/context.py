"""Stage 0: gather the facts every later stage judges on. Code only, no model calls."""
from __future__ import annotations

import os
import re
import subprocess

from .languages import detect_languages, detect_frameworks

OVERRIDE_PREFIXES = ("lang", "strategy", "structure", "model")
_PATH_TOKEN = re.compile(r"[\w./-]+\.\w{1,6}|[\w-]+(?:/[\w.-]+)+")


# ------------------------------------------------------------------ pure helpers

def parse_labels(labels) -> dict:
    out = {k: [] for k in OVERRIDE_PREFIXES} | {"flags": []}
    for raw in labels:
        label = raw.strip()
        if not label:
            continue
        prefix, sep, value = label.partition(":")
        if sep and prefix in OVERRIDE_PREFIXES and value.strip():
            out[prefix].append(value.strip())
        else:
            out["flags"].append(label)
    return out


def path_hints(text: str, repo_files) -> list[str]:
    """Repo files that the task text mentions by name, path or folder."""
    tokens = {t.strip("./`'\"") for t in _PATH_TOKEN.findall(text or "")}
    tokens = {t for t in tokens if len(t) > 2}
    hits = set()
    for f in repo_files:
        for t in tokens:
            if f == t or f.endswith("/" + t) or f.startswith(t.rstrip("/") + "/"):
                hits.add(f)
                break
    return sorted(hits)[:200]


def build(*, mode, number, title, body, labels, repo_files, changed_files, diff_text, numstat, cfg, read) -> dict:
    overrides = parse_labels(labels)
    hints = path_hints(f"{title}\n{body}", repo_files)
    if changed_files:
        source, lang_paths = "changed_files", changed_files
    elif hints:
        source, lang_paths = "path_hints", hints
    else:
        source, lang_paths = "repo", repo_files
    known = set(cfg["lang"])
    forced_langs = [l for l in overrides["lang"] if l in known]
    languages = detect_languages(lang_paths, cfg["detect"]["extensions"], cfg["detect"]["min_share"], forced_langs)
    languages = {l: s for l, s in languages.items() if l in known}
    adds = sum(a for a, _ in numstat)
    dels = sum(d for _, d in numstat)
    return {
        "mode": mode,
        "number": number,
        "title": title,
        "body": body,
        "overrides": overrides,
        "languages": languages,
        "language_source": "label" if forced_langs else source,
        "frameworks": detect_frameworks(repo_files, cfg.get("framework", []), read),
        "changed_files": list(changed_files)[:300],
        "path_hints": hints,
        "diff_stats": {"files": len(changed_files), "additions": adds, "deletions": dels},
        "diff_excerpt": diff_text,
    }


def jev_state(ctx: dict, max_chars: int) -> dict:
    """What Jev sees. Lean on purpose: irrelevant context lowers Jev's accuracy."""
    state = {
        "mode": "continue an open pull request" if ctx["mode"] == "pr" else "implement an issue",
        "task_title": ctx["title"],
        "task_body": (ctx["body"] or "")[: max_chars // 3],
        "languages": ctx["languages"],
        "frameworks": ctx["frameworks"],
        "relevant_files": (ctx["changed_files"] or ctx["path_hints"])[:60],
    }
    if ctx.get("diff_excerpt"):
        state["existing_diff_excerpt"] = ctx["diff_excerpt"][: max_chars // 2]
    return state


# ------------------------------------------------------------------ shell

def _git(*args) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def _read(path: str) -> str:
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read(200_000)


def gather(cfg: dict) -> dict:
    env = os.environ
    mode = "pr" if env.get("AI_EVENT") == "pull_request" else "issue"
    labels = ",".join(filter(None, [env.get("AI_ISSUE_LABELS", ""), env.get("AI_PR_LABELS", "")])).split(",")
    repo_files = _git("ls-files").splitlines()
    changed, diff_text, numstat = [], "", []
    if mode == "pr":
        base = f"origin/{env['AI_BASE_REF']}"
        changed = _git("diff", "--name-only", f"{base}...HEAD").splitlines()
        diff_text = _git("diff", f"{base}...HEAD")[:60_000]
        for line in _git("diff", "--numstat", f"{base}...HEAD").splitlines():
            a, d, *_ = line.split("\t")
            numstat.append((int(a) if a.isdigit() else 0, int(d) if d.isdigit() else 0))
    return build(
        mode=mode, number=int(env.get("AI_NUMBER", "0") or 0),
        title=env.get("AI_TITLE", ""), body=env.get("AI_BODY", ""),
        labels=labels, repo_files=repo_files, changed_files=changed,
        diff_text=diff_text, numstat=numstat, cfg=cfg, read=_read,
    )
