# Next

Last updated: 2026-12-03.

## crossroads

The plan is `crossroads/docs/crossroads-plan.md`. The survey design, approved on 2026-11-30, is `crossroads/docs/crossroads-survey-sketch.md`. Phase 1, "facts only", is built and passed its done check on 2026-12-01; the results and the decision point are written under "Phase 1: facts only" in the plan. It landed on `main` with PR #3 on 2026-12-01.

1. **Phase 2 groundwork.** Plan item 5 is done, and its two follow-ups landed on `main` with PR #5: the verdict gates on a margin of at least 0.45 alone, and a thin entry pick is flagged as a close call on the card and in the log (`catalog_pick_close`). See "Jev semantics" in `crossroads/docs/crossroads-architecture.md`. Before detectors are tuned, phase 2 must settle the two phase 1 findings in the plan: the component cut is too coarse on real repositories, and TypeScript props interfaces inflate abstractness.

2. **Plan item 10: collect TypeScript decisions on the new catalog.** The code change and the first TypeScript batch are on `feat/crossroads-item10-languages` (2026-12-03); see "Code change and the TypeScript batch, 2026-12-03" under item 10 in `crossroads/docs/crossroads-plan.md`. Once merged, run `/crossroads:smell` on relai-board units until at least three decisions pick an idiom entry, and watch `same` against the open track (an entry at 0.8 or above in most runs is removed). Before the Python batch, decide how to keep the `open_case` description from growing (now about 810 tokens): shorter cues, or full cues only in the `open_case` reply.
3. **Plan item 9: several Jev calls on a close call.** No longer waiting on item 6. The note found that the paired runs cannot isolate the judge, because each run writes new proposals, so a comparison of the stand-in and Jev on one shared packet fits here.

Waiting on the user:

- Review and merge the PR from `feat/crossroads-item10-languages` (code change, six TypeScript entries, Go and TypeScript card fixes, the narrowed `if_ladder` cue; opened 2026-12-03).

