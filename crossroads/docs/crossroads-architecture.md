# crossroads: two tracks, a blind judge, and a chooser

A Claude Code plugin for one decision: what to do about a code smell. It is the fifth tool in this project and the first that runs inside an interactive session.

## The problem

smellfix, whittle and the triage pipeline all answer a smell the same way: Claude observes, Jev picks a strategy from a fixed catalog, Claude applies it. Three things are missing.

1. **The catalog is the ceiling.** Nine strategies cover eleven smells. Feature envy, primitive obsession, a flag argument, dead code, a function that only needs splitting: none of them maps to an entry, so the pipeline has nothing to say. Claude knows what to do about all of them and is never asked.
2. **Nobody compares.** When the catalog does have an entry, it is the only proposal. Whether a plain Extract Function would have served better is never tested.
3. **The pipeline decides.** whittle and triage run to a result and report. In active work the developer, or the agent doing the task, knows things the pipeline does not: what the task needs, what is about to be deleted, what the tests cover.

## The idea

Run both tracks, judge them blind, and hand the choice to whoever is doing the work.

- **Code** grounds every observed smell against the file, maps smells to catalog entries, composes the briefs, fixes the order the judge sees, applies the thresholds and keeps the record.
- **Claude** observes the smells, and writes both proposals in separate contexts: one bound to a catalog card, one free.
- **Jev** picks the catalog entry, then judges the two proposals without knowing which is which.
- **The chooser**, a person or an agent, picks. The verdict is advice.

## Process graph

```mermaid
flowchart TD
  T([Unit in active work: /crossroads:smell, Claude's own initiative, or the note after an edit]) --> O1

  O1(["1 · Observe<br/>smell id, exact quote, note"])
  O1 --> G2["2 · Ground<br/>quote must be in the unit"]
  G2 -->|nothing verified| H
  G2 --> M3["3 · Map<br/>smells → catalog entries, by weight"]
  M3 --> P4{{"4 · Pick entry<br/>choice: one entry, or none"}}

  P4 -->|entry| B5a(["5a · By the book<br/>one card, same form"])
  P4 -->|none| O5
  M3 --> O5(["5b · Open<br/>no catalog, same form"])
  B5a --> V6
  O5 --> V6["6 · Validate<br/>form, limits, relative paths<br/>order fixed by case id"]

  V6 --> J7{{"7 · Judge, blind<br/>choice: 1, 2 or leave<br/>noul: same change?<br/>score ×3 per proposal"}}
  J7 --> D8["8 · Decide<br/>map back to tracks, clear or close call,<br/>merge when the same change"]
  D8 --> C9[/"9 · Choose<br/>person: asked · agent: picks with a reason · handoff: stops"/]
  C9 -->|leave| R11
  C9 -->|catalog or open| A10(["10 · Apply<br/>listed files only, tests before and after"])
  A10 --> R11["11 · Record<br/>decisions.jsonl"]

  H[/"Hand back: no smell could be verified"/]

  classDef code fill:#e8ecf2,stroke:#5b6b82,color:#1b2433
  classDef jev fill:#d8f0ec,stroke:#1f8a7a,color:#0b2f2a
  classDef claude fill:#f6e3d6,stroke:#b8612f,color:#3d1d0b
  classDef human fill:#f6dde3,stroke:#b03a5b,color:#3d0d1c
  class G2,M3,V6,D8,R11 code
  class P4,J7 jev
  class O1,B5a,O5,A10 claude
  class C9,H,T human
```

## Who decides what

| Step | Actor | Question | Gate |
|---|---|---|---|
| 1 Observe | Claude (the session) | Which smells are in this unit? Closed vocabulary from `catalog.toml`, or `other:<name>` | At most four; one exact line each |
| 2 Ground | code | Is the quoted line in the unit? Is the smell offered for the unit's language? | Not found → smell dropped. None left → hand back. Not offered → kept as `other:<id>` |
| 3 Map | code | Which entries do the smells point to? | `other:` smells and the three size smells point to none; an entry not offered for the unit's language is skipped |
| 4 Pick entry | Jev `choice` | Which entry would make this unit easier to read and change, or none? | An answer outside the candidates is discarded. No Jev → heaviest mapping |
| 5a By the book | Claude (subagent, read-only) | What does this card do to this unit? | May answer "leave" when the card's "Fits when" fails |
| 5b Open | Claude (subagent, read-only) | What would you do, from everything you know? | May answer "leave" |
| 6 Validate | code | Is each proposal in the form? | Missing title, steps or files, or an absolute path → rejected with the list |
| 7 Judge | Jev `choice` + `noul` + `score` × 6 | Which proposal, or leave? Same change? Removes the cause, fits, risk? | A choice that is not an option is an error |
| 8 Decide | code | How firm is the verdict? | Margin of the top probability over the runner-up ≥ 0.45 → clear, else a close call. Same ≥ 0.8 → one merged option |
| 9 Choose | person or agent | Catalog, open, or leave as is? | An agent must give a reason; a person who overrides a clear verdict is asked for an optional one. A second choice on one case is refused |
| 10 Apply | Claude (the session) | Carry out the chosen steps | Only the listed files. One repair, then revert |
| 11 Record | code | – | One line per choice, one per outcome |

## Design choices

**The open track is where Claude's knowledge enters.** The catalog track cannot leave its card. The open track has no card. Its agent is told to find the cause behind the smells and to draw on named refactorings, language idioms, domain modelling, deleting code and leaving code alone. Smells outside the vocabulary reach this track only, so the tool now has an answer for them.

**Smells and entries are scoped by language.** Since 2026-12-03 a smell can carry the same `languages` list that entries already had, and in both places an empty or missing list means every language. The list is an allow-list rather than an exclusion list, so that smells and entries are scoped by one rule that reads the same way everywhere; the cost is that a smell kept away from one language has to name the others, and a language the list does not name, such as Java or Rust, loses that smell too. The first use is Go: `interleaved_error_checks` and `manual_collection_loop` list Python, TypeScript and C# only, because in Go a run of `if err != nil` checks and a loop that appends are the shapes the Go guides prescribe, and the cards they point to would steer a Go unit away from its own idiom (see "Existing entries that fit some languages badly" in `crossroads-style-catalog.md`).

A catalog smell that an observer reports for a language it does not list is not dropped, because the observer did see something real and the open track can still judge whether it matters there. Grounding keeps it as `other:<id in kebab case>`, for example `other:interleaved-error-checks`, with the weight of an out-of-catalog smell, `in_catalog` false and an `outside_languages` field naming the catalog id it came from, so it reaches the open track only and points at no entry. Rewriting the id, rather than keeping the catalog id with a flag, means every later step, from the candidate mapping to the log's count of smells outside the catalog, already treats it correctly without knowing about languages. The vocabulary in the `open_case` tool description is the same for every unit, because it is built once when the server lists its tools, so it marks a scoped smell with its languages instead of leaving it out. It lists only the ids, because it is loaded in every session; the cues come from the `vocabulary` tool, which reads them from the catalog the repository loads and, given the unit's file, lists only the smells offered for its language, as does the vocabulary returned with a malformed `open_case` call.

The unit's language label comes from its file extension in `ground.py`, and JavaScript files (`.js`, `.jsx`, `.mjs` and `.cjs`) keep the label `javascript` on the case. For catalog scoping alone, `config.catalog_language` reads `javascript` as `typescript`, because the TypeScript entries apply to JavaScript unchanged or nearly so, and listing both names on every entry would make it easy to forget one. That table is the only place the alias lives, and the catalog loader refuses a `languages` list that names `javascript`, since such an entry could never match.

**Both proposals use one form.** Jev's pick alone is a label, "decision-table", while a free proposal is a paragraph with a sketch. A judge would favour the detailed one. So a second agent turns the picked entry into a proposal in the same form as the open one: title, technique, summary, steps, sketch, files, behavior change, risk, what it leaves.

**The tracks do not see each other.** Each proposal is written by a subagent with its own context. The open brief does not name the picked entry or its card. A test asserts that.

**The judge is blind.** Jev sees "proposal 1" and "proposal 2". Which track comes first is fixed by a hash of the case id, so it is even across cases and the same on a re-run. The order is recorded with every decision, so the log shows whether the verdict follows position.

**"Leave as is" is always an option.** Either track may answer that nothing should change, the judge can choose it, and the chooser can pick it. A leave is recorded with its reason like any other choice.

**The verdict is advice.** The chooser sees the probabilities, the confidence, whether the verdict is clear, and three rubric scores per proposal. Then it chooses. An agent that chooses must state its reason, and the code refuses a choice without one. A person may choose without a reason, but when the pick goes against a clear verdict, the skill asks for one line, offering "No reason" and "Gut feeling" beside the typed answer. Each option carries `overrides_clear_verdict`, computed by the same rule that later records `followed_verdict`, so the question is asked exactly when the log will count an override.

**The chooser is a setting.** `human` asks through AskUserQuestion. `agent` lets the session decide. `handoff` stops after the card so another agent or a pipeline can call `choose`. `auto` asks a person when one can be asked. The same four calls exist as MCP tools and as a command line, so an agent outside Claude Code can run the whole decision.

**The record is the eval set.** `decisions.jsonl` holds, per choice: the catalog version, smells, both techniques, order, probabilities, confidence, scores, who chose what and why, whether that overrode a clear verdict, and the test result. From it:
- how often the chooser follows Jev, overall and when the verdict was clear, and how many of a person's clear-verdict overrides carry a reason (an agent must always give one, so its overrides are left out) (records written before `overrode_clear_verdict` existed derive it from `clear` and `followed_verdict`)
- whether the verdict goes to the proposal shown first
- which open-track techniques keep winning: candidates for the catalog
- which `other:` smells keep turning up: candidates for the vocabulary
- how the picks split by catalog version

**The log names the catalog it was decided under.** From 2026-12-03, `catalog.toml` has a top-level `version`, written as the date of the change and a counter for that day (`2026-12-03.1`), and every case and decision record carries it as `catalog_version`. The plan adds language idioms to the catalog while decisions are still being collected to tune the thresholds, and without the version a statistic would mix decisions made against different vocabularies and entry lists with no way to separate them. A date reads at a glance and sorts in order, which a bare counter does not, and the day counter covers a second change on the same day. Records written before the field existed, and decisions made against a catalog without a version, are counted under `unversioned`, so older logs read as before.

**Active work gets a note, not an interruption.** After an edit, a hook measures the function that was touched. Python comes from the syntax tree; brace languages from text with strings and comments blanked. Above the thresholds it adds one line to Claude's context: finish the step, then offer the skill. Once per function, three per session, never in a subagent, never blocking.

**No dependencies.** Python 3.11 standard library only. Jev is called over plain HTTP. A test sends the same question through this adapter and through `typesafe-sdk` 0.7.6 to a local endpoint and compares the two request bodies.

**Without a key it still runs.** The entry is picked by smell weight, and a `blind-judge` agent answers the same typed questions. Its answers carry no probabilities, the card says so, and the log marks the decision `calibrated: false`.

## What Jev sees

For the entry pick: language, unit name, task in one sentence, the unit's code with line numbers, the smells with their quotes, and each candidate's one-line summary.

For the judgment: the same, plus both proposals without their source, and any argument a track gave for leaving the code. Code longer than 24,000 characters of state is cut in the middle.

## Jev semantics

This section answers plan item 5. The numbers come from one live run of `crossroads/scripts/jev_probe.py` on 2026-12-01 at 19:42 UTC against `jev-latest` at `https://api.typesafe.ai`. The run sent 25 requests and none failed, and its full output is in `.crossroads/jev-probe/20261201T194208Z.json`. The packets are five synthetic judgments and two entry picks written for the probe, not real cases, so the relationships below are firm but the stability figures rest on one packet and should be read as a first measurement.

**For a `choice`, `confidence` is the mean of the top probability and the margin.** Across all seven choice answers, `confidence` equals `(top + margin) / 2` to within 0.01, where margin is the top probability minus the runner-up. A near-twin judgment at 0.67 against 0.32 gets confidence 0.50, and a one-sided one at 0.94 against 0.06 gets 0.91. This also explains the two live answers from 2026-11-30: the entry pick at probability 0.57 with confidence 0.35 implies a runner-up near 0.44, and the judgment at 0.73 with confidence 0.60 implies a runner-up near 0.26. The consequence for the verdict rule is that `min_confidence` already contains the margin. Confidence of at least 0.6 means top plus margin is at least 1.2, and since top cannot exceed 1, the margin is then at least 0.2, so the separate `min_margin` gate of 0.15 could never be the one that turned a verdict into a close call. With two options, top is (1 + margin) / 2, so confidence 0.6 needed a margin of at least 0.467, or about 0.73 against 0.27. The first version of this section, committed earlier on 2026-12-01, said roughly 0.70 against 0.30; that was a mistake, since 0.70 against 0.30 gives confidence 0.55.

**For a `score`, the value is the expected level and `confidence` tracks the top probability.** The returned score equals the probability-weighted mean of the levels to within 0.03 in all 48 score answers, which is why scores such as 1.52 or 3.94 are not whole numbers; on the five-level legend none of 18 scores was a whole number. Confidence follows the top probability (Pearson r 0.95 on the four-level legend and 0.94 on the five-level one) but is not the same field: it falls to 0.0 when the distribution is close to flat, as with 0.27, 0.26, 0.16 and 0.31 over four levels, while the top probability there is still 0.31. The largest gap between the two was 0.31. No exact formula was found, so anything that gates on a score's confidence should treat it as "how peaked the distribution is" and not as a probability.

**Answers are stable when the same packet is sent again.** The `both_reasonable` packet was sent five times. The pick was the same proposal every time, with confidence between 0.86 and 0.94 and top probability between 0.91 and 0.96. The "same change" noul was 0.04 in all five runs. The six scores moved by at most 0.26 between runs (the fix score of the first proposal ranged from 1.39 to 1.65) and their confidences by at most 0.21. On this packet, repeating a call would not change a verdict; whether close calls are equally stable is not measured and belongs to plan item 9.

**One request carries at least 16 questions, and latency does not depend on the count.** Requests with 1, 2, 4, 8 and 16 questions all succeeded in 0.18 to 0.33 seconds, with no trend. Every request in the run took between 0.17 and 0.36 seconds.

**24,000 characters of state is not a limit Jev enforces.** States of 20,000, 24,000, 28,000, 48,000 and 96,000 characters were all accepted, in 0.20 to 0.36 seconds, and the pick stayed on the same proposal at confidence 0.98 to 1.00. The padding was unrelated filler code appended after the unit, so this shows that Jev accepts large states and is not distracted by appended noise. It does not show that Jev reads and uses content far into a long state. `max_state_chars` remains our own setting, and raising it is a choice to make with a real long unit.

**A five-level legend behaves like the four-level one.** Scores spread across the whole range, from 0.18 to 3.94, and the relationship between confidence and the top probability held (r 0.94). Nothing in the run argues against five levels where the distinction is worth asking for.

**Which field each threshold uses.** On 2026-12-01, after this probe, the verdict was changed to gate on the margin alone, and the entry pick gained a close-call flag. Gating on the probabilities keeps the rule readable on the card ("0.73 against 0.27"), does not depend on Jev's confidence formula, which is confirmed only on seven answers with two or three options, and leaves item 6 one setting to tune instead of two that overlap. A weak entry pick is flagged rather than rejected, because rejecting it would drop the catalog track and the blind judgment of its proposal is the real gate. The thresholds in `config.toml` now read these fields:

| Setting | Value | Reads | What it means |
|---|---|---|---|
| `judge.min_margin` | 0.45 | top minus runner-up of the `pick` probabilities; for a merged pair, both tracks summed against leave | at or above it the verdict is clear, below it a close call; about 0.73 against 0.27, close to the old gate of confidence 0.6 |
| `judge.min_margin`, again | 0.45 | top minus runner-up of the `entry` probabilities | below it the entry pick is marked `close`; the card says so and names the runner-up, the log records `catalog_pick_close`, and the entry is still used |
| `judge.same_threshold` | 0.8 | the `same` noul | probability that both proposals are the same change |
| `jev.max_state_chars` | 24,000 | characters of state JSON | our own limit; Jev accepted 96,000 |

Jev's `confidence` is still recorded on the verdict, the entry pick and the log, but no rule reads it. The verdict and the log now also carry the `margin`.

## Plugin layout

```
.claude-plugin/plugin.json       manifest
.claude-plugin/marketplace.json  the folder doubles as a local marketplace
.mcp.json                        core server: vocabulary, open_case, judge_case, choose, close_case, decision_log
skills/smell/SKILL.md            the six steps
skills/log/SKILL.md              reads the decision log
agents/open-track.md             free proposal, read-only
agents/by-the-book.md            one card, read-only
agents/blind-judge.md            stands in for Jev
hooks/hooks.json                 PostToolUse on Edit, Write, MultiEdit (the note);
                                 PreToolUse on Agent and PostToolUse on the core tools (the line)
catalog/catalog.toml             the versioned smells and entries, scoped by language
catalog/cards/*.md               fits when, steps, traps, done when
lib/crossroads/                  pure: ground, tracks, judge, card, stats, measure, nudge, announce
                                 shell: api, jev, store, config
scripts/                         mcp_server.py, crossroads.py, nudge.py, announce.py
tests/                           140 tests, no network
```

Every step is a pure function between two shell calls, as in the other tools: `packet()` → decider → `decide()`.

## Relation to the other tools

| | Triage, whittle | journeyman | repo-primer | crossroads |
|---|---|---|---|---|
| Runs | CI or CLI, per task | CLI, per task | when code or catalog changes | inside a Claude Code session |
| Proposals | one, from the catalog | one, from recipes | – | two: catalog and open |
| Jev's role | picks the strategy | – | fit, form, faithfulness | picks the entry, then judges between the tracks |
| Who decides | the pipeline | the pipeline | the pipeline | the chooser |
| Claude is | the Messages API | the Messages API | the Messages API | the session and its subagents |

crossroads needs no Anthropic key. The session is Claude.

## What is verified, and what is not

This section was last brought in line with the evidence on 2026-11-30, for version 0.1.1.

**Verified**

- 140 tests, no network, one of them skipped when `typesafe-sdk` is not installed: grounding, mapping, the entry pick, the proposal form, blindness, order, the verdict rules, merging, the card, every gate in the four calls, the log statistics, the measure for Python, TypeScript, C# and Go, the hook scripts as subprocesses, and the MCP server as a subprocess.
- The Jev adapter and `typesafe-sdk` 0.7.6 send the same request body to a local System One endpoint. Retries on 503, a hard stop on 401, and a missing or mistyped answer are tested.
- The MCP server completes a handshake, tool listing and tool calls with the official `mcp` Python client 2.3.0.
- `claude plugin validate --strict` passed on Claude Code 2.1.332 for version 0.1.0. A marketplace install of 0.1.0 loaded 2 skills, 3 agents, 1 hook and 1 MCP server, at about 400 tokens always-on. Version 0.1.1, which adds two hook entries, passed `--strict` again on 2026-11-30, with only an ICON_MISSING warning.
- A full open → judge → choose → close run through the command line on a sample file.
- **A live Claude Code session has run the skill end to end.** On 2026-11-30, in the relai-board repository, case `20261130-091713-5c8d9f` on `startPush` in `src/components/PushModal.tsx` went through every step: observe, ground, the entry pick, both tracks, the blind judgment, the choice, the apply and the record. The person chose the catalog proposal, Claude applied it with tests passing, and the outcome was recorded at 09:22 UTC; the change was committed in relai-board as `c301389`. Earlier the same day, case `20261130-085949-168ce2` on `handleAddFromMarkdown` in `src/App.tsx` ran without a key as far as the stand-in's verdict, with the `blind-judge` agent deciding, and was never chosen, so it is not in the record.
- **The live Jev API has answered both questions.** In case `20261130-091713-5c8d9f`, Jev picked `functional-core-shell` at probability 0.57 with confidence 0.35, then judged the two proposals blind and chose the open track at probability 0.73 with confidence 0.60, which the code counted as a clear verdict. The decision is in `relai-board/.crossroads/decisions.jsonl` with `calibrated: true`, and the person chose against the verdict without giving a reason. This is one decision; nothing has been tuned from it.
- **The note after an edit has fired in a live session.** On 2026-11-30 at 08:48 UTC, in a session in this repository, an edit to `crossroads/lib/crossroads/announce.py` made the PostToolUse hook add its note to Claude's context for `from_result` (cognitive complexity 19, nesting 3, 23 lines). The evidence is the session transcript, not a case, because a note opens no case.
- **The announce hook (version 0.1.1) runs on the real events.** On 2026-11-30, a headless run of Claude Code 2.1.332 in a throwaway directory, with the mock Jev, captured a PreToolUse event with `tool_name` `Agent` and `subagent_type` `crossroads:open-track`, and a PostToolUse event for `open_case` whose `tool_response` is a list of content blocks, `[{"type": "text", "text": "<the server's JSON>"}]`. Both events are test fixtures now, `announce.from_result` reads exactly that shape, and the stream carried the line as an informational system message, which is the documented path for `systemMessage`. Earlier relai-board sessions on the same day show the PreToolUse lines for all three agents and the PostToolUse lines for `open_case` and `judge_case`.
- **The announce line shows in the interactive terminal.** On 2026-11-30, in a relai-board session with the key set, case `20261130-160234-f8252d` on `handleAddFromMarkdown` in `src/App.tsx` showed the user four lines: `open_case` asking Jev for the catalog entry, the PreToolUse lines for the open track and for by the book, and `judge_case` asking Jev to judge. Jev then chose the catalog track at 0.55 against 0.44 with confidence 0.33, a close call.

**Not verified**

- **The announce line after a failed Jev call.** Version 0.1.1 writes it after the call instead of before it, and it is tested, but it has not been seen live. The PreToolUse line for the stand-in judge has also not been seen in the terminal with this version, because the run that showed the lines had a key.
- **The stand-in against Jev.** No unit has been run both with and without the key, so how often the `blind-judge` agent agrees with Jev is unknown.
- **The thresholds.** 0.45 margin, 0.8 for "same change" and the nudge's 15 / 5 / 80 are untuned starting values. One calibrated decision is not enough to tune them.
- **The cards.** The nine cards were written for this plugin and have been followed once, in the live case above. Whether they serve better than the triage catalog's own playbooks is untested.
- **The skill text and the three agent prompts beyond one case.** One full run and one partial run show the steps work; they say nothing yet about how the proposals or the agent chooser behave across units and languages.

## Assumptions to check

- **The catalog.** The first 14 smells and 9 entries follow the triage pipeline's smell table; the six TypeScript idiom entries and their smells added on 2026-12-03 come from the language style guides (see `crossroads-style-catalog.md`). The cards were written for this plugin, because the triage `catalog/` folder was not readable from where this was built. Point `[catalog] dir` at your own folder to replace them.
- **Jev judging its own pick.** Jev chose the catalog entry and then judges a proposal built on it. The judgment is blind to source, but a preference for its own pick cannot be ruled out. The log's share of catalog verdicts, next to how often the chooser follows them, is the check.
- **Thresholds.** 0.45 margin (which replaced 0.6 confidence and 0.15 margin on 2026-12-01), 0.8 for "same change", and the nudge's 15 / 5 / 80 are starting values.
- **Jev context size.** 24,000 characters is the same guess as in whittle. On 2026-12-01 Jev accepted states up to 96,000 characters (see "Jev semantics"), so the limit is ours, but whether Jev uses content that far into a state is not shown.
- **Plugin MCP tool names.** The skill pre-approves `mcp__plugin_crossroads_core__*`, the form the Claude Code documentation gives as of November 2026.
- **`python3` is 3.11 or later** where Claude Code starts the server and the hook.
- **The key.** `TYPESAFE_API_KEY` comes from the environment. Plugin `userConfig` could hold it in the keychain, but what an unset option does to a stdio server's environment is not documented, so it was left out.

## Next steps

The ordered work now lives in `crossroads-plan.md`, section "Before the survey"; this list only summarises where it stands as of 2026-11-30. The first runs have happened: one function was run end to end with the key (relai-board case `20261130-091713-5c8d9f`) and one was run without it but never chosen (case `20261130-085949-168ce2`), so the original first two steps are begun but not finished.

1. Commit the announce hook together with this document (plan items 2 and 3).
2. Pin down what Jev's `confidence` and probabilities mean, with numbers, before any threshold depends on them (plan item 5).
3. Reach ten decisions, six of them calibrated, in at least two languages, with at least three units run both with and without the key so the stand-in can be compared with Jev. Then read `/crossroads:log` and tune the thresholds only from there (plan item 6).
4. Let a case be abandoned before it is chosen, so unchosen runs such as `20261130-085949-168ce2` stay in the record (plan item 7).
5. Replace the cards with the triage catalog's own playbooks, add an open-track technique to the catalog once it has won three times, and wire `--chooser handoff` into the night runner. The playbooks and the night runner are plan item 8; the open-track rule is not in the plan yet.
