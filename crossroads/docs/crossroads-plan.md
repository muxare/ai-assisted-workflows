# crossroads: plan from the current plugin to the survey mode

Written on 2026-11-30, after the survey sketch (`crossroads-survey-sketch.md`) was approved as the direction. The plan is iterative: each phase ends at a decision point where the evidence may change the design, and when it does, the change is recorded in the sketch and here. A finished item or phase keeps a short status in this document; its full result and the decisions taken on the way go into `crossroads-plan-log.md`.

## Status on 2026-12-06

Items 1 to 6 are done, and so is phase 1. Item 7 is open and gates phase 4 only; item 8 can happen any time. Item 9's machinery is built and waits for review in PR #14, with the live run still to do. Item 10 is in step four, the check, with two of the three TypeScript decisions it needs. Phase 2 has started: the groundwork for its two phase 1 findings is in PR #13. The day-to-day next steps are in `NEXT.md` at the repository root. The results and decisions recorded along the way, including the starting point on 2026-11-30, are in `crossroads-plan-log.md`, so that this document stays a plan.

## Before the survey

The survey leans on Jev, on the announce hook to count Claude's calls, and on the case record. Those have to be trustworthy first. The work below is ordered; each item says whether it gates the survey.

**1. Remove the stray `.crossroads/` folder in this repository.** Trial cases on fixtures are not real decisions and would pollute the record that later becomes an eval set. Delete the folder and add `.crossroads/` to the root `.gitignore`. This is housekeeping and gates nothing. Done when `git status` no longer lists it.

**2. Verify the announce hook in a live session, then commit it.** Three things are assumed and unverified: that the subagent tool is named `Agent` (the PreToolUse matcher depends on it), the real shape of `tool_response` for MCP tools in PostToolUse (`announce.from_result` guesses four shapes), and that `systemMessage` reaches the user. Run `/crossroads:smell` once with the key and once without, capture one real PostToolUse event as a test fixture, narrow or pin `from_result` against it, decide what the line says when a Jev call fails (today `asked` is set before the call), and re-run `claude plugin validate --strict`. This gates the survey, because the sketch's promise to count Claude's calls depends on this hook: agents are started by the skill, so code sees them nowhere else. Done when lines were seen for all three agents and for Jev in both tools, a test uses the captured event, validation passes, and the work is committed.

**3. Bring the documents in line with the evidence.** Update the test count, add `announce` to both layout blocks, and move the live session, the live Jev call and the live nudge into "Verified" with dates and case ids. Keep the stand-in against Jev, the thresholds, the cards and the meaning of Jev's `confidence` under "Not verified". The sketch builds on this document, so its claims should be true. Commit with item 2.

**4. Commit the relai-board record.** `relai-board/.crossroads/decisions.jsonl` holds the only calibrated decision there is, and the README says to commit it. Gates nothing; feeds item 6.

**5. Pin down what Jev's answers mean.** Jev's `confidence` is not the top probability (0.35 against 0.57, 0.60 against 0.73), and the code treats it two ways: `judge.decide` gates on confidence and margin, while `tracks.decide_pick` ignores confidence and accepted an entry at 0.35. The sketch keys several rules on noul probabilities and on "choice confidence below threshold". With a small script against live Jev, find out what `confidence` means for `choice` and `score`, how stable answers are when the same packet is sent five times, how many questions one request can carry and at what latency, whether 24,000 characters of state is a real limit, and how a five-level score legend behaves. This gates survey phase 2. Done when the architecture document has a "Jev semantics" section with numbers, and every threshold states which field it uses.

**Done, 2026-12-01.** The numbers are in "Jev semantics" in `crossroads-architecture.md`. The verdict now gates on a margin of at least 0.45 alone, and an entry pick below that margin is flagged as a close call but still used. The full result is in `crossroads-plan-log.md`.

**6. Reach ten decisions and read the log.** Aim for at least ten decisions, six of them calibrated, in at least two languages, with at least three units run both with and without the key so the stand-in can be compared with Jev. Change the skill so that a person who overrides a clear verdict is asked for an optional one-line reason; the only override on record has none. This runs alongside phases 1 and 2 and gates phase 3, where Jev starts deciding the fate of whole components. Done when a short note reports how often the chooser follows the verdict, whether the verdict favours the proposal shown first, the spread of entry-pick confidence, how often the stand-in agrees with Jev, and each threshold kept or changed with its reason.

**Done, 2026-12-02.** Twelve decisions, nine calibrated, in TypeScript, Python and Go. All thresholds stay as they are, keyless decisions stay out of threshold tuning, and a cleaner stand-in comparison is left to item 9. The note, with the figures for each question, is in `crossroads-plan-log.md`.

**7. Close the gaps in the case lifecycle.** A case can be opened and never chosen, and then it disappears from the record. Add a way to abandon a case before `choose`, and have the log report opened, chosen and abandoned. Add an optional context field to `open_case`, so a roadmap item can travel with the case; today `task` is cut at 300 characters. This gates phase 4 only.

**8. Work that gates nothing.** Replacing the cards with the triage playbooks once that catalog is reachable, tuning thresholds after item 6, and wiring `--chooser handoff` into a night runner can happen whenever.

**9. Experiment with several Jev calls to get past close calls.** A verdict counts as clear only when the margin of the top probability over the runner-up is at least 0.45 (`config.toml`, `judge.decide`; until 2026-12-01 it was confidence 0.6 and margin 0.15); below that the card calls it a close call and gives the chooser little to go on. Added on 2026-12-01: when a verdict comes back as a close call, try sending the same packet to Jev two or more times in parallel, each with the prompt framed from a slightly different angle, for example one weighing risk of the change, one weighing readability and one weighing how well the tests cover it. Then combine the answers into one verdict with a deliberate averaging rule, such as the mean of the probabilities weighted by each call's confidence, and test whether the combined verdict is clear more often without simply hiding real disagreement between the angles. The experiment needs item 5 first, because the stability numbers from sending one packet five times say how much of a close call is noise that averaging can remove, and it should be judged against the decisions collected in item 6. More prompt engineering on the judging question itself may turn out to be the better fix, but that is left for later. Gates nothing. Done when a short note compares close-call rates and agreement with the chooser for one call against several, and says whether the multi-call path is kept.

**10. Add language idioms from the style guides to the catalog.** Added on 2026-12-02. The catalog's fourteen smells and nine entries are language-neutral, and the open track is the only place a language's own idioms enter. This item adds a third kind of entry, `idiom`, scoped to one language through the `languages` field that entries already have and that `tracks.candidates` already filters on. The sources are the established style guides for the four languages the survey reads: PEP 8 and the Google Python Style Guide; the Google TypeScript Style Guide; the .NET coding conventions, the Framework Design Guidelines and the async guidance for C#; and Effective Go, Go Code Review Comments and the Google Go Style Guide. Most of what those guides say is formatting and naming, which linters and formatters already enforce, so a rule becomes a candidate only when no common linter fixes it automatically (ruff, typescript-eslint in its strict set, the .NET analyzers, go vet and staticcheck), when applying it changes the shape of a function or class and takes judgment, and when none of the nine existing entries already covers it.

The work runs in four steps. First, a reading pass, done alongside item 6 on a branch, writes the candidates per language with the guide section each comes from into `crossroads-style-catalog.md`. Second, nothing is merged into the live catalog until item 6 has its ten decisions and its note, because changing the vocabulary and the entry picks in the middle of that sample would mix two catalogs in the data item 6 has to read. Third, the code change: smells gain a `languages` field, grounding treats a smell from another language as `other:`, the log records a catalog version so decisions can be split by it, and the always-on size of the `open_case` description is measured again, since the vocabulary is listed there. TypeScript lands first, because most live runs happen in relai-board, then Python, then C# and Go. Fourth, the check: the open track is already told to draw on language idioms, so an idiom entry will often propose the same change. Done when each landed language has at least three decisions in which an idiom entry was picked, and every entry whose proposal Jev judged the same change as the open one (`same` at 0.8 or above) in most of its runs has been removed with that reason. Gates nothing, and does not conflict with item 8, since idiom entries add to the cards and replace none of them.

**Status, 2026-12-06.** Steps one to three are done: eighteen candidates in `crossroads-style-catalog.md`, cards in `style-catalog/cards/`, and the TypeScript batch live on catalog `2026-12-03.1`. In step four a decision counts when Jev picks an idiom entry for the catalog track; the person's choice is reported beside it. The tally is two of three, from relai-board, and no `same` has reached 0.8. The third run comes from `digital-mentor`, as set out in `item10-playbook.md`. Before the Python batch, the `open_case` description is cut to smell ids and language scope, and the skill fetches the full cues from code when it starts. Every decision taken along the way, with its date and reasons, is in `crossroads-plan-log.md`.

## The survey phases

Items 1 to 3 come first. Items 4, 6 and 8 run alongside phase 1. Item 5 must be done before phase 2, item 6 before phase 3, and item 7 before phase 4.

### Phase 1: facts only

A `crossroads.py survey-facts` command that extracts imports per language (Python from the syntax tree, TypeScript, C# and Go from text using `measure.blank`), resolves them (TypeScript path aliases, the Go module prefix, C# namespaces through `*.csproj`, Python package roots), builds the component graph with cycles, fan-in, fan-out, instability and distance from the main sequence, reads churn and co-change from git, computes hotspots as churn times cognitive complexity, and reads level 0 facts from build and deploy files, including which modules have tests. Facts get stable ids and are written under `.crossroads/survey/<id>/`. New modules are expected to be `facts.py`, `graph.py` (pure) and `history.py` (shell), with a `[survey]` section in `config.toml`. Tests use small fixture repositories with a known cycle and a domain module that imports a framework.

Done when it runs on relai-board, on the plugin itself and on one larger repository in under 30 seconds for about 800 files, and a hand check of ten imports per language resolves at least 90 percent correctly. At the decision point, languages with more than 20 percent unresolved imports are left out of level 1, and it is decided whether hotspots are ranked within each language, since Python and text-based complexity numbers are not comparable.

**Done, 2026-12-01.** Every repository ran in under two seconds, and the hand check resolved all 40 imports. No language is left out of level 1, and hotspots are ranked within each language. Two findings carried into phase 2: the component cut was too coarse on real repositories, and TypeScript props interfaces counted as abstract. The full result is in `crossroads-plan-log.md`.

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

Resolved on 2026-12-01: the contract stays, and hotspots are ranked within one language only (see `crossroads-plan-log.md`).

**A target picture can break track independence.** A test asserts that the open brief never names the catalog entry. A picture that says "move toward hexagonal" and is handed to both tracks would bring the catalog's vocabulary into the open track. Decide whether pictures name patterns, or the open track gets a version without them. Resolve in phase 4.

**Jev judges its own decisions.** In the survey, Jev decides the fate, picks the pattern, judges the proposal built on it and checks drift on its own roadmap. The chooser's recorded overrides, with reasons, are the only outside check, which is why item 6 adds the reason prompt.

**What to commit.** Raw facts are large and change with every re-survey. Commit pictures, findings, the roadmap and the survey record, and ignore raw facts or keep a summary.

**Import resolution is the bulk of phase 1.** `measure` extracts no imports today; C# namespaces, TypeScript aliases, generated code and polyglot repositories are the hard parts.

**Always-on cost grows.** The tool count goes from five to about thirteen, and tool descriptions load at session start. Measure the always-on tokens again after phase 3.

**Repository content leaves the machine.** From phase 2 on, component names, paths and excerpts go to Jev. Confirm that this is allowed before running on any repository other than your own; phase 1 is local only.
