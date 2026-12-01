# Next

Last updated: 2026-12-01.

## crossroads

The plan is `crossroads/docs/crossroads-plan.md`. The survey design, approved on 2026-11-30, is `crossroads/docs/crossroads-survey-sketch.md`. Phase 1, "facts only", is built and passed its done check on 2026-12-01; the results and the decision point are written under "Phase 1: facts only" in the plan. The work is uncommitted on `docs/crossroads-next-phase1`, on top of the unpushed NEXT.md commit, as the earlier branch note asked.

1. **Land phase 1.** Commit the phase 1 work (`lib/crossroads/{facts,graph,history,survey}.py`, `tests/test_facts.py`, `tests/test_survey.py`, `tests/fixtures/repos/`, the `[survey]` config section, the `survey-facts` command, and the README and plan updates), push the branch and open a PR that names the plan and phase 1. Since this branch now carries code, consider renaming it to something like `feat/crossroads-survey-facts` first.
2. **Plan item 6, the code part.** Change the smell skill so that a person who overrides a clear verdict is asked for an optional one-line reason. Then keep collecting decisions. The log in relai-board holds 2 so far, and the target is 10, with 6 calibrated, in at least two languages, and at least 3 units run both with and without the key.
3. **Plan item 5, Jev semantics**, must be done before phase 2. Script live Jev calls to find out what `confidence` means for `choice` and `score`, how stable answers are, and what the request and state limits are. Write a "Jev semantics" section with numbers into `crossroads/docs/crossroads-architecture.md`. Phase 2 must also settle the two phase 1 findings in the plan: the component cut is too coarse on real repositories, and TypeScript props interfaces inflate abstractness.

Waiting on the user: approval to commit, push and open the PR for step 1, and whether to rename the branch.
