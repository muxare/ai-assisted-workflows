# Next

Last updated: 2026-12-08.

## crossroads

The plan is `crossroads/docs/crossroads-plan.md`; its "Status" section says where each item stands, and `crossroads/docs/crossroads-plan-log.md` holds the results and decisions.

1. **Item 11: read the two dry runs on relai-board, then do one live night run.** The runner is `crossroads/scripts/night.py` on branch `feat/crossroads-night-runner` (plan item 11 in `crossroads/docs/crossroads-plan.md`, results in `crossroads/docs/crossroads-plan-log.md`). The dry-run commits are in the worktrees under `~/.crossroads/night/relai-board/work/` (`pushAll` on `night-dry/crossroads-app-pushall`, `parseMarkdown` on `night-dry/crossroads-markdown-parsemarkdown`), each with its would-be PR body as `<worktree>.pr.md`. The first live run, on 2026-12-08, took `pushAll` again and ended in `leave` (no PR; see the plan log). The second live run opened the first night pull request, muxare/relai-board#49 (`parseMarkdown`, draft, `check` green). Review it as you would any PR; merge or close it, and note why if you close it. Then decide on the launchd job. Install the launchd job (`night.py launchd`, README "Night run") only after that PR has been reviewed. Config: `~/.crossroads/night.toml`. The target is a scheduled GitHub Actions workflow running `claude -p` in CI (plan item 11, step four, chosen on 2026-12-08), still to come after the first live run. In CI the run is split in two, with a GitHub issue between the halves (step four of item 11). Comment from Mikael, 2026-12-08: "The crossroads plugin finds the units to work on and adds an issue for each, labelled `crossroads` plus the status labels. The plugin also picks the issue up and continues the process autonomously. The issue is only a tracking mechanism that I review in the morning."
2. **Item 10: run the third TypeScript idiom decision in digital-mentor.** Units and steps are in "The third run: digital-mentor" in `crossroads/docs/item10-playbook.md`: step D first, step E if D misses. Start a fresh `claude` session inside digital-mentor. Blocked on a clean tree there (see below). The installed plugin was updated to `0.4.0` on 2026-12-06 (catalog `2026-12-03.1`), so the run uses the `vocabulary` tool from PR #16; a fresh session loads it.
3. **Item 9: run the multi-call experiment live.** PR #14 is merged, so this is no longer blocked. The command and case list are in "Machinery, 2026-12-04." under item 9 in `crossroads/docs/crossroads-plan.md`.
4. **Tidy the plan after PRs #13 to #16 merged.** Record the #13 split check (SwedPaper 3 to 9 components with the default `split_share`; SkandiaFastigheterDriftvy 13 by default, 50 components, 93 edges and 4 cycles with `component_depth = 2`, tested in memory only) and move the "Groundwork" and "Machinery" notes from the plan into `crossroads/docs/crossroads-plan-log.md`. SwedPaper and SkandiaFastigheterDriftvy stay read-only: no file is added to them.

Waiting on you:

- Item 11: approve the first live night run (it pushes a branch and opens a draft PR in relai-board), and later the launchd job. Review and merge of PR #20 (`feat/crossroads-night-runner`) also wait on you.
- Commit the pending work in `~/source/repos/digital-mentor` (66 uncommitted changes on `feat/digital-mentor-build` on 2026-12-06). The unused branch `chore/crossroads-item10-runs` in relai-board can be deleted.
