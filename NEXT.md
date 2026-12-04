# Next

Last updated: 2026-12-04.

## crossroads

The plan is `crossroads/docs/crossroads-plan.md`. The survey design, approved on 2026-11-30, is `crossroads/docs/crossroads-survey-sketch.md`. Phase 1, "facts only", is built and passed its done check on 2026-12-01; the results and the decision point are written under "Phase 1: facts only" in the plan. It landed on `main` with PR #3 on 2026-12-01.

1. **Phase 2 groundwork: check the new component cut on the larger repositories.** Both phase 1 findings are fixed, uncommitted, on `feat/crossroads-phase2-groundwork` in the worktree `.claude/worktrees/agent-a90f4867ab82f66df` (2026-12-04): a `[survey] split_share` of 0.7 splits a dominant folder one level down, a repository can set `component_depth` in its own `.crossroads/config.toml`, and a TypeScript interface counts as abstract only with a method, call or construct signature, or when all its members are functions. On relai-board abstract types fell from 38 to 1 of 40. The split was not re-run on the private Python and C# repositories that prompted it; do that with `survey-facts --no-write` before detectors are tuned. See "Groundwork, 2026-12-04." under Phase 2 in the plan.

2. **Plan item 10: collect TypeScript decisions on the new catalog.** Follow `crossroads/docs/item10-playbook.md` (2026-12-04): update the plugin to 0.3.0 from `main`, settle relai-board's `chore/crossroads-log` and PRs #39-#41, then run `/crossroads:smell` with the key on `src/api/github.ts:searchIssues`, `src/App.tsx:loadBoard` and `src/storage/pinnedRepos.ts:write` until three decisions pick an idiom entry, watching `same` against the open track. relai-board has only these three good units, so a second TypeScript repository may be needed.
3. **Plan item 9: run the multi-call experiment live.** The machinery is built, uncommitted, on `feat/crossroads-item9-multicall` in the worktree `.claude/worktrees/agent-acf8c155580366e68` (2026-12-04): `lib/crossroads/multicall.py` combines the plain call and three angles (risk, readability, tests) by a confidence-weighted mean and reports disagreement beside the verdict, and `scripts/jev_multicall.py` rebuilds the packet from seven existing case files. Run it with the key (28 requests), hand the `standin/` packets to the `crossroads:blind-judge` agent, re-run with `--standin-answers`, then write the note item 9 asks for. The command and case list are in "Machinery, 2026-12-04." under item 9 in the plan.

4. **Keep the `open_case` description from growing, before the Python batch.** Recommended on 2026-12-04, not yet approved: neither of the two options in item 10. Full cues only in the `open_case` reply arrive too late, because the skill picks smell ids from the description before it calls the tool (`crossroads/skills/smell/SKILL.md:20`). Shorter cues would drop the exclusions that fixed wrong picks (the `if_ladder` narrowing on 2026-12-03, the single-adapter exception in `typed-failures`). Instead, `_vocabulary()` in `crossroads/scripts/mcp_server.py` lists only ids and language scope in the description (about 150 tokens instead of 810), and the skill fetches the full cues when it starts, from code rather than a copied file, because the catalog can be overridden per repository: a small `vocabulary` tool, or `decision_log` extended to return it. Then one line in the skill tells it to fetch them. Build it on its own branch once approved, re-measure the description, and record the decision under item 10 in `crossroads/docs/crossroads-plan.md`.

Waiting on the user:

- Review the two worktree branches above and say whether to commit them and open PRs.
- Merge `docs/crossroads-item10-playbook` (the playbook and the plugin version bump to 0.3.0) before the runs, so the plugin update picks up the new catalog.
- Approve or reject step 4 (ids only in the `open_case` description, full cues fetched by the skill).

