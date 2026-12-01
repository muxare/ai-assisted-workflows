# Next

Last updated: 2026-12-01.

## crossroads

The plan is `crossroads/docs/crossroads-plan.md`. The survey design, approved on 2026-11-30, is `crossroads/docs/crossroads-survey-sketch.md`. Phase 1, "facts only", is built and passed its done check on 2026-12-01; the results and the decision point are written under "Phase 1: facts only" in the plan. It landed on `main` with PR #3 on 2026-12-01.

1. **Plan item 6: collect decisions.** The reason prompt landed on `main` with PR #4 on 2026-12-01. When a person picks a card option flagged `overrides_clear_verdict`, the smell skill asks for an optional one-line reason, offering "No reason" or "Gut feeling" or free text. The log records `overrode_clear_verdict`, and `decision_log` reports how many of a person's clear-verdict overrides carry a reason. Runs without a Jev key never prompt, because the stand-in's verdict has `clear` None. Next: keep running `/crossroads:smell` on real units. The log in relai-board holds 2 decisions; the target is 10, with 6 calibrated, in at least two languages, and at least 3 units run both with and without the key. Then write the note that item 6 in `crossroads/docs/crossroads-plan.md` asks for. Units shortlisted on 2026-12-01 for the with-and-without-key runs: relai-board `src/workflows/parseInputs.ts:12` `parseWorkflowDispatchInputs`, relai-board `src/components/RepoSelector.tsx:38` `RepoSelector`, and FlowTeam `agent/src/cli.py:57` `chat_loop` (Python). Further single runs: relai-board `GitHubAPI` (`src/api/github.ts:33`), `Dashboard`, `Workflows`, `DispatchModal`; SwedPaper `reconciliation_pack` (`swedpaper/reports/reconciliation.py:166`), `simulate` (`swedpaper/synthetic/generator.py:339`), `cost_reels` (`swedpaper/engine/costing.py:469`).
2. **Plan item 5, Jev semantics**, must be done before phase 2. Script live Jev calls to find out what `confidence` means for `choice` and `score`, how stable answers are, and what the request and state limits are. Write a "Jev semantics" section with numbers into `crossroads/docs/crossroads-architecture.md`. Phase 2 must also settle the two phase 1 findings in the plan: the component cut is too coarse on real repositories, and TypeScript props interfaces inflate abstractness.

Plan item 9, added on 2026-12-01, is an experiment with several parallel Jev calls to get past close calls. It waits for items 5 and 6.

For item 5, `crossroads/scripts/jev_probe.py` is written on branch `feat/crossroads-jev-semantics` (uncommitted, tests pass in mock mode). With the key exported, run `python3 crossroads/scripts/jev_probe.py` from the repository root: about 25 live requests, results in `.crossroads/jev-probe/<time>.json`. Then write the "Jev semantics" section from that file.

Waiting on the user: a `TYPESAFE_API_KEY` exported in the session to run the item 5 probe live, and the choices on `/crossroads:smell` runs for item 6.
