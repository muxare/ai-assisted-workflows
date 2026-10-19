"""Run stages 1-3 against labelled cases and report how often triage picks what a human would.

Case format (one JSON object per line in .ai/evals/cases.jsonl):
  {"id": "...", "title": "...", "body": "...", "files": ["src/..."], "languages": {"csharp": 1.0},
   "labels": [], "expect": {"strategies": [...], "structures": [...], "model": "sonnet", "handback": false}}
`strategies: []` means "no specific strategy" is the right answer.
"""
from __future__ import annotations

import json

from . import filtering, jev, routing, selection
from .context import build, jev_state


def case_context(case: dict, cfg: dict) -> dict:
    ctx = build(mode="issue", number=0, title=case["title"], body=case.get("body", ""),
                labels=case.get("labels", []), repo_files=case.get("files", []), changed_files=[],
                diff_text="", numstat=[], cfg=cfg, read=lambda _: "")
    if case.get("languages"):
        ctx["languages"] = case["languages"]
    return ctx


def run_case(case: dict, cfg: dict, cat) -> dict:
    exp = case["expect"]
    ctx = case_context(case, cfg)
    state = jev_state(ctx, cfg["jev"]["max_state_chars"])
    out = {"id": case["id"], "expected_handback": bool(exp.get("handback"))}

    cands = filtering.candidates(ctx, cat)
    filt = filtering.decide(ctx, cands, jev.ask(state, filtering.questions(cands), cfg["jev"]["model"]), cfg, cat)
    out["status"] = filt["status"]
    if filt["status"] != "proceed":
        out["handback_at"] = "filter"
        return out
    kept = {x["id"] for x in filt["strategies"] + filt["structures"]}
    out["filter_recall"] = set(exp.get("strategies", []) + exp.get("structures", [])) <= kept

    sel = selection.decide(ctx, filt, jev.ask(state, selection.questions(filt, cat), cfg["jev"]["model"]), cfg, cat)
    out["status"] = sel["status"]  # 'escalate' counts as a miss for Jev-only accuracy
    out["strategies"], out["structures"] = sel["strategies"], sel["structures"]
    exp_s = exp.get("strategies", [])
    out["strategy_ok"] = (sel["strategies"][:1] == exp_s[:1]) if exp_s else not sel["strategies"]
    out["structure_ok"] = bool(sel["structures"]) and sel["structures"][0] in exp.get("structures", [])

    route = routing.decide(ctx, sel, jev.ask(state, routing.questions(), cfg["jev"]["model"]), cfg)
    out["model"] = route.get("model")
    if route["status"] != "proceed":
        out["handback_at"] = "route"
    out["model_ok"] = "model" not in exp or route.get("model") == exp["model"]
    return out


def report(results: list[dict]) -> str:
    def rate(key):
        vals = [r[key] for r in results if key in r]
        return f"{sum(vals)}/{len(vals)}" if vals else "–"
    handback_ok = sum(bool(r.get("handback_at")) == r["expected_handback"] for r in results)
    lines = ["### Triage eval", "",
             f"| Metric | Score |\n|---|---|\n| Filter recall | {rate('filter_recall')} |"
             f"\n| Primary strategy | {rate('strategy_ok')} |\n| Primary structure | {rate('structure_ok')} |"
             f"\n| Model tier | {rate('model_ok')} |\n| Handback correct | {handback_ok}/{len(results)} |"
             f"\n| Escalations | {sum(r['status'] == 'escalate' for r in results)} |", "",
             "| Case | Status | Strategies | Structures | Model | OK |", "|---|---|---|---|---|---|"]
    for r in results:
        ok = all(r.get(k, True) for k in ("filter_recall", "strategy_ok", "structure_ok", "model_ok"))
        lines.append(f"| {r['id']} | {r.get('handback_at') or r['status']} | {', '.join(r.get('strategies', []))} "
                     f"| {', '.join(r.get('structures', []))} | {r.get('model') or '–'} | {'✓' if ok else '✗'} |")
    return "\n".join(lines)


def load_cases(path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip() and not line.startswith("//")]
