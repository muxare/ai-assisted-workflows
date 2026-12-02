# Next

Last updated: 2026-12-02.

## crossroads

The plan is `crossroads/docs/crossroads-plan.md`. The survey design, approved on 2026-11-30, is `crossroads/docs/crossroads-survey-sketch.md`. Phase 1, "facts only", is built and passed its done check on 2026-12-01; the results and the decision point are written under "Phase 1: facts only" in the plan. It landed on `main` with PR #3 on 2026-12-01.

1. **Plan item 6: collect decisions.** The reason prompt landed on `main` with PR #4 on 2026-12-01. When a person picks a card option flagged `overrides_clear_verdict`, the smell skill asks for an optional one-line reason, offering "No reason" or "Gut feeling" or free text. The log records `overrode_clear_verdict`, and `decision_log` reports how many of a person's clear-verdict overrides carry a reason. Runs without a Jev key never prompt, because the stand-in's verdict has `clear` None. Next: the first round of runs (2026-12-02) brought the log to 9 decisions, 7 calibrated, in TypeScript, Python and Go, but none of the three pairs can be read: `RepoSelector` had no keyless run, and in FlowTeam and HollowWard the keyless run was applied before the run with the key, so the two halves judged different code. Run the three repair runs under "Results of the first round, and a correction" in `crossroads/docs/item6-playbook.md`. Each one runs in a worktree at the pre-refactor commit, is closed as abandoned, and its log lines are appended to the main log. That makes 12 decisions with 3 pairs. Then write the note that item 6 in `crossroads/docs/crossroads-plan.md` asks for, reading the logs in relai-board, FlowTeam and HollowWard together.
2. **Phase 2 groundwork.** Plan item 5 is done, and its two follow-ups landed on `main` with PR #5: the verdict gates on a margin of at least 0.45 alone, and a thin entry pick is flagged as a close call on the card and in the log (`catalog_pick_close`). See "Jev semantics" in `crossroads/docs/crossroads-architecture.md`. Before detectors are tuned, phase 2 must settle the two phase 1 findings in the plan: the component cut is too coarse on real repositories, and TypeScript props interfaces inflate abstractness.

3. **Plan item 10: language idioms from the style guides.** The proposal landed on `main` with PR #7 on 2026-12-02: `crossroads/docs/crossroads-style-catalog.md` holds seven language-neutral entries and eight single-language idioms, with draft cards for the neutral entries in `crossroads/docs/style-catalog/cards/` and complete drafts of the single-language idioms in `crossroads/docs/style-catalog/<language>.md`. The decisions are recorded in item 10 of the plan. Next: nothing goes into `catalog/catalog.toml` until item 6 has its note; then move the cards into `catalog/`. Optionally, before that, draft the flagged Go rule on a stored `context.Context`.

Plan item 9, added on 2026-12-01, is an experiment with several parallel Jev calls to get past close calls. It waits for item 6; item 5 found one packet stable across five sends, so close-call stability is what it must measure.

Waiting on the user: the choices on `/crossroads:smell` runs for item 6.
