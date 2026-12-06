# Next

Last updated: 2026-12-06.

## crossroads

The plan is `crossroads/docs/crossroads-plan.md`. The survey design, approved on 2026-11-30, is `crossroads/docs/crossroads-survey-sketch.md`. Phase 1, "facts only", is built and passed its done check on 2026-12-01; the results and the decision point are written under "Phase 1: facts only" in the plan. It landed on `main` with PR #3 on 2026-12-01.

1. **Phase 2 groundwork: check the new component cut on the larger repositories.** Both phase 1 findings are fixed, in PR #13 (`feat/crossroads-phase2-groundwork`) (2026-12-04): a `[survey] split_share` of 0.7 splits a dominant folder one level down, a repository can set `component_depth` in its own `.crossroads/config.toml`, and a TypeScript interface counts as abstract only with a method, call or construct signature, or when all its members are functions. On relai-board abstract types fell from 38 to 1 of 40. The split was not re-run on the private Python and C# repositories that prompted it; do that with `survey-facts --no-write` before detectors are tuned. See "Groundwork, 2026-12-04." under Phase 2 in the plan.

2. **Plan item 10: run the third TypeScript idiom decision in digital-mentor.** Two of three counted so far (Jev's entry pick for the catalog track, the meaning approved on 2026-12-06). The scan is in "The third run: digital-mentor" in `crossroads/docs/item10-playbook.md`: run step D (`packages/evals/src/offline/script-helpers.ts:toolCalls`, target `owned-state`) first, then step E (`packages/llm/src/foundry.ts:FoundryLlmProvider.structured`, target `typed-failures`) if D misses. Each run needs a fresh `claude` session started in digital-mentor, because the crossroads server logs to `CLAUDE_PROJECT_DIR` (`crossroads/lib/crossroads/store.py:21`). Blocked on digital-mentor's uncommitted work (see below). Then write the result under item 10 in `crossroads/docs/crossroads-plan.md`, as the playbook's last section says.
3. **Plan item 9: run the multi-call experiment live.** The machinery is built, in PR #14 (`feat/crossroads-item9-multicall`) (2026-12-04): `lib/crossroads/multicall.py` combines the plain call and three angles (risk, readability, tests) by a confidence-weighted mean and reports disagreement beside the verdict, and `scripts/jev_multicall.py` rebuilds the packet from seven existing case files. Run it with the key (28 requests), hand the `standin/` packets to the `crossroads:blind-judge` agent, re-run with `--standin-answers`, then write the note item 9 asks for. The command and case list are in "Machinery, 2026-12-04." under item 9 in the plan.

4. **Build the ids-only `open_case` description, before the Python batch.** Approved on 2026-12-06 and recorded under item 10 in `crossroads/docs/crossroads-plan.md` ("Decisions on the runs and on the description"). On its own branch: `_vocabulary()` in `crossroads/scripts/mcp_server.py` lists only smell ids and language scope (about 150 tokens instead of 810); the skill fetches the full cues from code when it starts, through a small `vocabulary` tool or an extended `decision_log`, because the catalog can be overridden per repository; one line in `crossroads/skills/smell/SKILL.md` tells it to. Re-measure the description and record the number under item 10.

Waiting on the user:

- Item 10: commit the pending work in `~/source/repos/digital-mentor` (66 uncommitted changes on `feat/digital-mentor-build` on 2026-12-06, mostly the move of document tools into `packages/documents`) so the runs start from a clean tree. Branch `chore/crossroads-item10-runs` in relai-board went unused and can be deleted.
- Review and merge PR #13 (phase 2 groundwork) and PR #14 (item 9 machinery), all opened 2026-12-04.

