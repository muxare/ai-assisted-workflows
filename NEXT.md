# Next

Last updated: 2026-12-01.

## crossroads

The plan is `crossroads/docs/crossroads-plan.md`. The survey design, approved on 2026-11-30, is `crossroads/docs/crossroads-survey-sketch.md`. Phase 1, "facts only", is built and passed its done check on 2026-12-01; the results and the decision point are written under "Phase 1: facts only" in the plan. It landed on `main` with PR #3 on 2026-12-01.

1. **Plan item 6: collect decisions.** The reason prompt landed on `main` with PR #4 on 2026-12-01. When a person picks a card option flagged `overrides_clear_verdict`, the smell skill asks for an optional one-line reason, offering "No reason" or "Gut feeling" or free text. The log records `overrode_clear_verdict`, and `decision_log` reports how many of a person's clear-verdict overrides carry a reason. Runs without a Jev key never prompt, because the stand-in's verdict has `clear` None. Next: keep running `/crossroads:smell` on real units. The log in relai-board holds 2 decisions; the target is 10, with 6 calibrated, in at least two languages, and at least 3 units run both with and without the key. Then write the note that item 6 in `crossroads/docs/crossroads-plan.md` asks for. Units shortlisted on 2026-12-01 for the with-and-without-key runs: relai-board `src/workflows/parseInputs.ts:12` `parseWorkflowDispatchInputs`, relai-board `src/components/RepoSelector.tsx:38` `RepoSelector`, and FlowTeam `agent/src/cli.py:57` `chat_loop` (Python). Further single runs: relai-board `GitHubAPI` (`src/api/github.ts:33`), `Dashboard`, `Workflows`, `DispatchModal`; SwedPaper `reconciliation_pack` (`swedpaper/reports/reconciliation.py:166`), `simulate` (`swedpaper/synthetic/generator.py:339`), `cost_reels` (`swedpaper/engine/costing.py:469`).
2. **Phase 2 groundwork.** Plan item 5 is done, and its two follow-ups are made on `feat/crossroads-jev-semantics`: the verdict gates on a margin of at least 0.45 alone, and a thin entry pick is flagged as a close call on the card and in the log (`catalog_pick_close`). See "Jev semantics" in `crossroads/docs/crossroads-architecture.md`. Before detectors are tuned, phase 2 must settle the two phase 1 findings in the plan: the component cut is too coarse on real repositories, and TypeScript props interfaces inflate abstractness.

Plan item 9, added on 2026-12-01, is an experiment with several parallel Jev calls to get past close calls. It waits for item 6; item 5 found one packet stable across five sends, so close-call stability is what it must measure.

Waiting on the user: the choices on `/crossroads:smell` runs for item 6, and review and merge of PR #5 (`feat/crossroads-jev-semantics`: Jev semantics, the margin gate and the entry flag).
