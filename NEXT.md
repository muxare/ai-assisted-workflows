# Next

Last updated: 2026-12-06.

## crossroads

The plan is `crossroads/docs/crossroads-plan.md`; its "Status" section says where each item stands, and `crossroads/docs/crossroads-plan-log.md` holds the results and decisions.

1. **Item 10: build the ids-only `open_case` description.** Approved on 2026-12-06 and not blocked. On its own branch, `_vocabulary()` in `crossroads/scripts/mcp_server.py` lists only smell ids and language scope, the skill fetches the full cues when it starts (a small `vocabulary` tool or an extended `decision_log`), and one line in `crossroads/skills/smell/SKILL.md` says so. Re-measure the description (810 tokens today) and record it under item 10.
2. **Item 10: run the third TypeScript idiom decision in digital-mentor.** Units and steps are in "The third run: digital-mentor" in `crossroads/docs/item10-playbook.md`: step D first, step E if D misses. Start a fresh `claude` session inside digital-mentor. Blocked on a clean tree there (see below).
3. **Item 9: run the multi-call experiment live**, once PR #14 is merged. The command and case list are in "Machinery, 2026-12-04." under item 9 in the plan on that branch.

Waiting on you:

- Commit the pending work in `~/source/repos/digital-mentor` (66 uncommitted changes on `feat/digital-mentor-build` on 2026-12-06). The unused branch `chore/crossroads-item10-runs` in relai-board can be deleted.
- Review and merge PRs #13, #14 and #15, in any order (they merge cleanly in all six orders). The split check for #13 ran on 2026-12-06: SwedPaper goes from 3 to 9 components with the default `split_share`; SkandiaFastigheterDriftvy stays at 13 by default and reaches 50 components, 93 edges and 4 cycles with `component_depth = 2`, tested in memory only. SwedPaper and SkandiaFastigheterDriftvy are read-only for this work: no config or other file is added to them. After #13 merges, record the check and move the "Groundwork" and "Machinery" notes from the plan into `crossroads/docs/crossroads-plan-log.md`.
