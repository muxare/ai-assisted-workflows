"""Render the decision record as markdown for the PR body, PR comment and step summary."""
from __future__ import annotations


def _ids(items) -> str:
    return ", ".join(f"`{i}`" for i in items) or "–"


def decision_table(rec: dict) -> str:
    ctx = rec["context"]
    rows = [("Languages", ", ".join(f"{l} ({s:.0%})" for l, s in ctx["languages"].items())
             + f" · from {ctx['language_source']}")]
    if "filter" in rec:
        f = rec["filter"]
        rows.append(("Atomic (Jev)", f.get("atomic", "–")))
        if f.get("status") == "proceed":
            rows.append(("Candidates (Jev filter)",
                         ", ".join(f"`{x['id']}` {x['relevance']:.2f}" for x in f["strategies"] + f["structures"])))
    if rec.get("select", {}).get("status") == "proceed":
        s = rec["select"]
        conf = s.get("confidence") or s.get("jev", {}).get("confidence") or {}
        conf_text = ", ".join(f"{k} {v:.2f}" for k, v in conf.items())
        rows += [("Structure", _ids(s["structures"])), ("Strategy", _ids(s["strategies"])),
                 ("Error style", f"`{s['error_style']}`"),
                 ("Selected by", s["source"] + (f" (Jev confidence: {conf_text})" if conf_text else ""))]
        if s.get("rationale"):
            rows.append(("Escalation rationale", s["rationale"]))
    if rec.get("route", {}).get("status") == "proceed":
        r = rec["route"]
        rows.append(("Model", f"`{r['model']}`, max {r['max_turns']} turns · " + "; ".join(r["reasons"])))
    if "verify_ok" in rec:
        rows.append(("Verify", "passed" if rec["verify_ok"] else "**failed**"))
    if rec.get("conform", {}).get("status") == "scored":
        c = rec["conform"]
        rows.append(("Conformance (Jev, 0–2)", ", ".join(f"`{k}` {v}" for k, v in c["scores"].items())))
        rows.append(("Scope creep (Jev)", c["scope_creep"]))
    if "conform" in rec:
        c = rec["conform"]
        rows.append(("Ready for review", "yes" if c["ready"] else "no – " + "; ".join(c["reasons"])))
    return "| Decision | Value |\n|---|---|\n" + "\n".join(f"| {k} | {v} |" for k, v in rows)


def handback_comment(rec: dict, stage: str, reason: str) -> str:
    return (f"Not implemented automatically. Stage **{stage}** handed this back: {reason}.\n\n"
            "To steer it, add `strategy:<id>`, `structure:<id>`, `lang:<id>` or `model:<haiku|sonnet|opus>` "
            "labels (or split the task), then add `ai-implement` again.\n\n"
            f"<details><summary>Triage record</summary>\n\n{decision_table(rec)}\n\n</details>")


def pr_body(rec: dict, claude_summary: str) -> str:
    ctx = rec["context"]
    head = f"Closes #{ctx['number']}\n\n" if ctx["mode"] == "issue" else ""
    return (f"{head}### Triage decision\n\n{decision_table(rec)}\n\n"
            f"<details><summary>Claude summary</summary>\n\n{claude_summary.strip() or '(none)'}\n\n</details>\n\n"
            f"<sub>catalog {rec.get('catalog_version', '?')} · decision record in workflow artifacts</sub>\n")
