# crossroads: plan from the current plugin to the survey mode

Written on 2026-11-30, after the survey sketch (`crossroads-survey-sketch.md`) was approved as the direction. The plan is iterative: each phase ends at a decision point where the evidence may change the design, and when it does, the change is recorded in the sketch and here.

## Where things stand on 2026-11-30

The test suite passes: 60 tests, one skipped (`test_same_body_as_the_typesafe_sdk`, because `typesafe-sdk` is not installed). The README and the architecture document still say 57.

The branch `crossroads-plugin` carries uncommitted work for version 0.1.1: the announce hook (`lib/crossroads/announce.py`, `scripts/announce.py`, two new hook entries), an `asked` field in `api.open_case` and `api.judge_case`, and three new tests. The installed plugin in the Claude Code plugin cache is identical to the working tree, so this uncommitted code is what runs in live sessions.

The architecture document lists a live session and a live Jev call as not verified. Both have now happened once, in the relai-board repository. Case `20261130-091713-5c8d9f` on `PushModal.tsx:startPush` reached live Jev: the entry pick was `functional-core-shell` at probability 0.57 with confidence 0.35, and the judgment went to the open track at probability 0.73 with confidence 0.60, which counted as a clear verdict. The person chose the catalog proposal against that verdict, with no reason given, applied it with tests passing, and committed it as `c301389`. The nudge hook also fired once live. That is one recorded decision; nothing has been tuned or evaluated from it.

The repository root holds an untracked `.crossroads/` folder with one case on the `AlarmService.cs` fixture, run without a key and never chosen. relai-board holds a second case that was judged but never chosen.

## Before the survey

The survey leans on Jev, on the announce hook to count Claude's calls, and on the case record. Those have to be trustworthy first. The work below is ordered; each item says whether it gates the survey.

**1. Remove the stray `.crossroads/` folder in this repository.** Trial cases on fixtures are not real decisions and would pollute the record that later becomes an eval set. Delete the folder and add `.crossroads/` to the root `.gitignore`. This is housekeeping and gates nothing. Done when `git status` no longer lists it.

**2. Verify the announce hook in a live session, then commit it.** Three things are assumed and unverified: that the subagent tool is named `Agent` (the PreToolUse matcher depends on it), the real shape of `tool_response` for MCP tools in PostToolUse (`announce.from_result` guesses four shapes), and that `systemMessage` reaches the user. Run `/crossroads:smell` once with the key and once without, capture one real PostToolUse event as a test fixture, narrow or pin `from_result` against it, decide what the line says when a Jev call fails (today `asked` is set before the call), and re-run `claude plugin validate --strict`. This gates the survey, because the sketch's promise to count Claude's calls depends on this hook: agents are started by the skill, so code sees them nowhere else. Done when lines were seen for all three agents and for Jev in both tools, a test uses the captured event, validation passes, and the work is committed.

**3. Bring the documents in line with the evidence.** Update the test count, add `announce` to both layout blocks, and move the live session, the live Jev call and the live nudge into "Verified" with dates and case ids. Keep the stand-in against Jev, the thresholds, the cards and the meaning of Jev's `confidence` under "Not verified". The sketch builds on this document, so its claims should be true. Commit with item 2.

**4. Commit the relai-board record.** `relai-board/.crossroads/decisions.jsonl` holds the only calibrated decision there is, and the README says to commit it. Gates nothing; feeds item 6.

**5. Pin down what Jev's answers mean.** Jev's `confidence` is not the top probability (0.35 against 0.57, 0.60 against 0.73), and the code treats it two ways: `judge.decide` gates on confidence and margin, while `tracks.decide_pick` ignores confidence and accepted an entry at 0.35. The sketch keys several rules on noul probabilities and on "choice confidence below threshold". With a small script against live Jev, find out what `confidence` means for `choice` and `score`, how stable answers are when the same packet is sent five times, how many questions one request can carry and at what latency, whether 24,000 characters of state is a real limit, and how a five-level score legend behaves. This gates survey phase 2. Done when the architecture document has a "Jev semantics" section with numbers, and every threshold states which field it uses.

**Result, 2026-12-01.** A live probe of 25 requests ran without a failure, and its numbers are in the "Jev semantics" section of `crossroads-architecture.md`. A choice's confidence is the mean of its top probability and its margin, so `min_confidence` at 0.6 already forces a margin of at least 0.2 and `min_margin` never binds. A score is the expected level, and its confidence tracks how peaked the distribution is. One packet sent five times gave the same pick every time. A request carried 16 questions and a state of 96,000 characters without trouble, at about 0.2 seconds. Both follow-ups were settled the same day: the verdict now gates on a margin of at least 0.45 alone, replacing confidence 0.6 and margin 0.15, and an entry pick below that margin is flagged as a close call on the card and in the log but still used.

**6. Reach ten decisions and read the log.** Aim for at least ten decisions, six of them calibrated, in at least two languages, with at least three units run both with and without the key so the stand-in can be compared with Jev. Change the skill so that a person who overrides a clear verdict is asked for an optional one-line reason; the only override on record has none. This runs alongside phases 1 and 2 and gates phase 3, where Jev starts deciding the fate of whole components. Done when a short note reports how often the chooser follows the verdict, whether the verdict favours the proposal shown first, the spread of entry-pick confidence, how often the stand-in agrees with Jev, and each threshold kept or changed with its reason.

**7. Close the gaps in the case lifecycle.** A case can be opened and never chosen, and then it disappears from the record. Add a way to abandon a case before `choose`, and have the log report opened, chosen and abandoned. Add an optional context field to `open_case`, so a roadmap item can travel with the case; today `task` is cut at 300 characters. This gates phase 4 only.

**8. Work that gates nothing.** Replacing the cards with the triage playbooks once that catalog is reachable, tuning thresholds after item 6, and wiring `--chooser handoff` into a night runner can happen whenever.

**9. Experiment with several Jev calls to get past close calls.** A verdict counts as clear only when the margin of the top probability over the runner-up is at least 0.45 (`config.toml`, `judge.decide`; until 2026-12-01 it was confidence 0.6 and margin 0.15); below that the card calls it a close call and gives the chooser little to go on. Added on 2026-12-01: when a verdict comes back as a close call, try sending the same packet to Jev two or more times in parallel, each with the prompt framed from a slightly different angle, for example one weighing risk of the change, one weighing readability and one weighing how well the tests cover it. Then combine the answers into one verdict with a deliberate averaging rule, such as the mean of the probabilities weighted by each call's confidence, and test whether the combined verdict is clear more often without simply hiding real disagreement between the angles. The experiment needs item 5 first, because the stability numbers from sending one packet five times say how much of a close call is noise that averaging can remove, and it should be judged against the decisions collected in item 6. More prompt engineering on the judging question itself may turn out to be the better fix, but that is left for later. Gates nothing. Done when a short note compares close-call rates and agreement with the chooser for one call against several, and says whether the multi-call path is kept.

## The survey phases

Items 1 to 3 come first. Items 4, 6 and 8 run alongside phase 1. Item 5 must be done before phase 2, item 6 before phase 3, and item 7 before phase 4.

### Phase 1: facts only

A `crossroads.py survey-facts` command that extracts imports per language (Python from the syntax tree, TypeScript, C# and Go from text using `measure.blank`), resolves them (TypeScript path aliases, the Go module prefix, C# namespaces through `*.csproj`, Python package roots), builds the component graph with cycles, fan-in, fan-out, instability and distance from the main sequence, reads churn and co-change from git, computes hotspots as churn times cognitive complexity, and reads level 0 facts from build and deploy files, including which modules have tests. Facts get stable ids and are written under `.crossroads/survey/<id>/`. New modules are expected to be `facts.py`, `graph.py` (pure) and `history.py` (shell), with a `[survey]` section in `config.toml`. Tests use small fixture repositories with a known cycle and a domain module that imports a framework.

Done when it runs on relai-board, on the plugin itself and on one larger repository in under 30 seconds for about 800 files, and a hand check of ten imports per language resolves at least 90 percent correctly. At the decision point, languages with more than 20 percent unresolved imports are left out of level 1, and it is decided whether hotspots are ranked within each language, since Python and text-based complexity numbers are not comparable.

**Result of the done check, 2026-12-01.** The command ran on relai-board (54 TypeScript files, 0.24 seconds), on the plugin itself (0.3 seconds), on a larger private repository with 365 C# and 225 TypeScript files and 352 commits (1.7 seconds), and on two smaller private repositories in Go (81 files, 0.4 seconds) and Python (107 files, 1.2 seconds). A generated repository of 821 Python files and 301 commits took 1.1 seconds, so the 30-second budget is far away. The hand check drew ten imports per language at random, six resolved as internal and four classed as external, from the larger repository for C# and TypeScript and from the Go and Python repositories. All 40 were right. A C# `using` points at one representative file of the namespace in each project it reaches, and a Go import at the first non-test file of the package, which is enough for a component graph but not for file-level facts. The unresolved share was 3.5 percent of internal-looking imports on relai-board and 0 percent elsewhere, so no language is left out of level 1. Hotspots are ranked within each language only, as recorded under the `measure` risk below.

Two findings carry into phase 2. First, the component cut is coarse on real repositories: the Python repository has one package beside `notebooks/` and `scripts/` and comes out as three components, and the C# repository gives 13 components with 6 edges, one per project. A source root is split one level down only when all its production files sit in one folder, so a dominant package with small siblings is not split. The detectors need a finer cut there, either a split when one folder holds most production files or a per-repository `component_depth`. Second, TypeScript props interfaces count as abstract types, which makes abstractness, and with it distance from the main sequence, close to meaningless for React code. Neither blocks phase 1, but both should be settled before detectors are tuned on these numbers.

### Phase 2: detectors and Jev's confirm round, without Claude

An architecture catalog (`catalog/architecture.toml`) with one row per detector: level, parameters, cue, weight and the noul statement Jev is asked. Pure modules `detect.py` for candidate findings and `confirm.py` for the Jev questions per part and the drop, uncertain or keep decision. `jev.fit_state` learns to trim lists, since survey states have no `code` field, and `jev.mock` learns scripted answers, since today it answers every noul with 0.2 and would drop every candidate. A `survey-confirm` command reports candidates, dropped, uncertain and kept, and the questions sent.

Done when it has run twice on each of the three repositories, about thirty candidates per repository have been labelled by hand, and Jev's agreement with those labels, the width of the uncertain band and the stability between runs are known. This is the main decision point of the plan. If Jev agrees on about 80 percent of what it keeps and the uncertain band is at most about a quarter, the design stands and the thresholds are set from this data. If the band is above 40 percent or agreement is near chance, ask narrower questions with excerpts and re-run. If that still fails, the sketch's "Jev as the main decider" is rewritten so that Claude confirms and Jev weighs and orders.

### Phase 3: `/crossroads:survey` for levels 0 and 1

The MCP tools `open_survey`, `confirm_findings`, `add_findings`, `decide_targets` and `approve_picture`, mirrored on the command line; pattern cards under `catalog/`; the `surveyor` and `describer` agents and a typed-question stand-in for runs without a key; the skill itself; grouped announce lines; `picture-L<n>.md` and a `surveys.jsonl` record of approvals and overrides. "None fits" is recorded but has no open track yet.

Done when a level 0 and 1 walk has run in a live session on relai-board and on one larger repository, plus one run without a key, and the report shows Jev questions and Claude calls with their reasons. At the decision point, look at how often Jev's fate decisions are overridden, the rate of "none fits", how often the describer disagrees with Jev, and whether level 0 is worth keeping for repositories with one deployable.

### Phase 4: level 2, level 3 ranking, the roadmap and `/crossroads:next`

Level 2 facts (public surface, hotspot weights), level 3 ranking with a Jev score on top of a `measure` prefilter, a pure `plan.py` that applies the ordering rules and Jev's size and safety questions, `roadmap.jsonl`, the `next_item` and `close_item` tools and their skill, and unit items handed to `/crossroads:smell` with the target picture as context.

Done when relai-board has a roadmap and at least three items have been worked through, including a unit case and a safety net, with green tests after each. At the decision point, check whether any item failed to land as one change, whether safety nets crowd out everything else, and whether the target picture changes what the tracks propose for a unit.

### Phase 5: re-survey, drift and the open track for parts

Re-run the facts and compare them with the approved pictures, ask Jev the drift question per open item and re-plan, and add the open track for a part only if phase 3 showed "none fits" or low confidence often enough to justify it. Done when, after at least five closed items, the re-survey confirms that most structural moves did what they were meant to.

## Risks and contradictions to resolve on the way

**Without a key there is no uncertain band.** The stand-in answers noul questions as true or false, so Claude's second look never runs. The sketch's "fixed rule" for keyless runs has to be defined, without inventing probabilities. Resolve in phase 3.

**Score scales are legends, not ranges.** On the wire a score is a float index over a labelled legend, and Jev returned 1.87 on a legend of four levels. The sketch's "score 1–5" should become named legends. Resolve in phase 2.

**`measure` starts to gate decisions.** Its contract says nothing it computes gates a decision. The survey uses it for hotspots and ranking, so either the contract and its tests change or ranking stays within one language. Resolve in phase 1.

Resolved in phase 1 on 2026-12-01: the contract stays, and ranking stays within one language. `graph.hotspots` ranks churn times cognitive complexity per language, with a `rank` that counts from one inside each language, so a Python score is never placed against a C# score. Nothing in the survey gates on a hotspot; it only orders candidates for a person or a later level to look at. `measure.py`'s docstring says so, and `tests/test_survey.py` asserts that ranks are per language.

**A target picture can break track independence.** A test asserts that the open brief never names the catalog entry. A picture that says "move toward hexagonal" and is handed to both tracks would bring the catalog's vocabulary into the open track. Decide whether pictures name patterns, or the open track gets a version without them. Resolve in phase 4.

**Jev judges its own decisions.** In the survey, Jev decides the fate, picks the pattern, judges the proposal built on it and checks drift on its own roadmap. The chooser's recorded overrides, with reasons, are the only outside check, which is why item 6 adds the reason prompt.

**What to commit.** Raw facts are large and change with every re-survey. Commit pictures, findings, the roadmap and the survey record, and ignore raw facts or keep a summary.

**Import resolution is the bulk of phase 1.** `measure` extracts no imports today; C# namespaces, TypeScript aliases, generated code and polyglot repositories are the hard parts.

**Always-on cost grows.** The tool count goes from five to about thirteen, and tool descriptions load at session start. Measure the always-on tokens again after phase 3.

**Repository content leaves the machine.** From phase 2 on, component names, paths and excerpts go to Jev. Confirm that this is allowed before running on any repository other than your own; phase 1 is local only.
