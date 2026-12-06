# Next

Last updated: 2026-12-06.

## crossroads

The plan is `crossroads/docs/crossroads-plan.md`; its "Status" section says where each item stands, and `crossroads/docs/crossroads-plan-log.md` holds the results and decisions.

1. **Item 10: run the third TypeScript idiom decision in digital-mentor.** Units and steps are in "The third run: digital-mentor" in `crossroads/docs/item10-playbook.md`: step D first, step E if D misses. Start a fresh `claude` session inside digital-mentor. Blocked on a clean tree there (see below). If the run should use the new `vocabulary` tool, merge the ids-only PR and bump the plugin version (still 0.3.0) first.
2. **Item 9: run the multi-call experiment live.** PR #14 is merged, so this is no longer blocked. The command and case list are in "Machinery, 2026-12-04." under item 9 in `crossroads/docs/crossroads-plan.md`.
3. **Tidy the plan after PRs #13 to #15 merged.** Record the #13 split check (SwedPaper 3 to 9 components with the default `split_share`; SkandiaFastigheterDriftvy 13 by default, 50 components, 93 edges and 4 cycles with `component_depth = 2`, tested in memory only) and move the "Groundwork" and "Machinery" notes from the plan into `crossroads/docs/crossroads-plan-log.md`. SwedPaper and SkandiaFastigheterDriftvy stay read-only: no file is added to them.

Waiting on you:

- Review and merge the PR for `feat/crossroads-item10-ids-only` (ids-only `open_case` description and the `vocabulary` tool, item 10). It must merge before the Python idiom batch. Result and measurements are under item 10 in `crossroads/docs/crossroads-plan-log.md`.
- Commit the pending work in `~/source/repos/digital-mentor` (66 uncommitted changes on `feat/digital-mentor-build` on 2026-12-06). The unused branch `chore/crossroads-item10-runs` in relai-board can be deleted.
