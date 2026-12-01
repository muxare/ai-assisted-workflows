# Next

Last updated: 2026-12-01.

## crossroads

The plan is `crossroads/docs/crossroads-plan.md`. Items 1 to 4 of "Before the survey" are done: the relai-board decision log landed on its `master` with relai-board PR #37 on 2026-12-01. The survey design, approved on 2026-11-30, is `crossroads/docs/crossroads-survey-sketch.md`.

1. **Start phase 1, "facts only".** Build the `crossroads.py survey-facts` command: imports per language, resolved; the component graph with cycles, fan-in, fan-out, instability and distance; churn and co-change from git; hotspots; and level 0 facts from build and deploy files. The plan expects new modules `facts.py`, `graph.py` (pure) and `history.py` (shell), a `[survey]` section in `config.toml`, and fixture repositories with a known cycle. Resolve the plan's risk "`measure` starts to gate decisions" here. Details are in the plan, under "Phase 1: facts only".
2. **Plan item 6, the code part.** Change the smell skill so that a person who overrides a clear verdict is asked for an optional one-line reason. Then keep collecting decisions. The log in relai-board holds 2 so far, and the target is 10, with 6 calibrated, in at least two languages, and at least 3 units run both with and without the key.
3. **Plan item 5, Jev semantics**, must be done before phase 2. Script live Jev calls to find out what `confidence` means for `choice` and `score`, how stable answers are, and what the request and state limits are. Write a "Jev semantics" section with numbers into `crossroads/docs/crossroads-architecture.md`.

Branch note: the commit that wrote this NEXT.md sits unpushed on `docs/crossroads-next-phase1`. Do the phase 1 work on this same branch, so the commit is pushed and merged with the first phase 1 commit rather than in a PR of its own.

Waiting on the user: nothing.
