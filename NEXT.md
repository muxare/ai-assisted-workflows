# Next

Last updated: 2026-12-02.

## crossroads

The plan is `crossroads/docs/crossroads-plan.md`. The survey design, approved on 2026-11-30, is `crossroads/docs/crossroads-survey-sketch.md`. Phase 1, "facts only", is built and passed its done check on 2026-12-01; the results and the decision point are written under "Phase 1: facts only" in the plan. It landed on `main` with PR #3 on 2026-12-01.

1. **Phase 2 groundwork.** Plan item 5 is done, and its two follow-ups landed on `main` with PR #5: the verdict gates on a margin of at least 0.45 alone, and a thin entry pick is flagged as a close call on the card and in the log (`catalog_pick_close`). See "Jev semantics" in `crossroads/docs/crossroads-architecture.md`. Before detectors are tuned, phase 2 must settle the two phase 1 findings in the plan: the component cut is too coarse on real repositories, and TypeScript props interfaces inflate abstractness.

2. **Plan item 10: the code change, starting with TypeScript.** Item 6 is done: its note, under item 6 in `crossroads/docs/crossroads-plan.md` (2026-12-02), reports twelve decisions and keeps every threshold, which lifts the hold on the catalog. Next is step three of item 10: smells gain a `languages` field, grounding treats a smell from another language as `other:`, the log records a catalog version, and the `open_case` description size is measured again. Then move the TypeScript entries in, starting with `owned-listeners`, together with the fixes to existing entries listed under "Reading pass and decisions, 2026-12-02". The drafts are in `crossroads/docs/style-catalog/cards/` and `crossroads/docs/style-catalog/<language>.md`. Two findings from the note go with it: duplication (four `other:duplicated-*` smells) is a candidate for the vocabulary, and the by-the-book agent answered "leave" to two picks, one at 0.95, so check those cards' cues against their steps.
3. **Plan item 9: several Jev calls on a close call.** No longer waiting on item 6. The note found that the paired runs cannot isolate the judge, because each run writes new proposals, so a comparison of the stand-in and Jev on one shared packet fits here.

Waiting on the user:

- Review and merge the PR from the branch `docs/crossroads-item6-note`, which carries the item 6 note (opened 2026-12-02).
- The decision logs the note reads are not committed in their repositories: `relai-board/.crossroads/decisions.jsonl` is modified on `refactor/repo-selector-list`, and `.crossroads/` is untracked in FlowTeam (on `fix/cli-async-input`) and HollowWard (on `refactor/balance-run`). Commit them, or the sample behind the note can be lost.
- Choose which of items 10 and 9 to start first.
