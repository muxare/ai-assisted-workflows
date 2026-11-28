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
| 1 Observe | Claude (the session) | Which smells are in this unit? Closed vocabulary of 14 ids, or `other:<name>` | At most four; one exact line each |
| 2 Ground | code | Is the quoted line in the unit? | Not found → smell dropped. None left → hand back |
| 3 Map | code | Which entries do the smells point to? | `other:` smells and the three size smells point to none |
| 4 Pick entry | Jev `choice` | Which entry would make this unit easier to read and change, or none? | An answer outside the candidates is discarded. No Jev → heaviest mapping |
| 5a By the book | Claude (subagent, read-only) | What does this card do to this unit? | May answer "leave" when the card's "Fits when" fails |
| 5b Open | Claude (subagent, read-only) | What would you do, from everything you know? | May answer "leave" |
| 6 Validate | code | Is each proposal in the form? | Missing title, steps or files, or an absolute path → rejected with the list |
| 7 Judge | Jev `choice` + `noul` + `score` × 6 | Which proposal, or leave? Same change? Removes the cause, fits, risk? | A choice that is not an option is an error |
| 8 Decide | code | How firm is the verdict? | Confidence ≥ 0.6 and margin ≥ 0.15 → clear, else a close call. Same ≥ 0.8 → one merged option |
| 9 Choose | person or agent | Catalog, open, or leave as is? | An agent must give a reason. A second choice on one case is refused |
| 10 Apply | Claude (the session) | Carry out the chosen steps | Only the listed files. One repair, then revert |
| 11 Record | code | – | One line per choice, one per outcome |

## Design choices

**The open track is where Claude's knowledge enters.** The catalog track cannot leave its card. The open track has no card. Its agent is told to find the cause behind the smells and to draw on named refactorings, language idioms, domain modelling, deleting code and leaving code alone. Smells outside the vocabulary reach this track only, so the tool now has an answer for them.

**Both proposals use one form.** Jev's pick alone is a label, "decision-table", while a free proposal is a paragraph with a sketch. A judge would favour the detailed one. So a second agent turns the picked entry into a proposal in the same form as the open one: title, technique, summary, steps, sketch, files, behavior change, risk, what it leaves.

**The tracks do not see each other.** Each proposal is written by a subagent with its own context. The open brief does not name the picked entry or its card. A test asserts that.

**The judge is blind.** Jev sees "proposal 1" and "proposal 2". Which track comes first is fixed by a hash of the case id, so it is even across cases and the same on a re-run. The order is recorded with every decision, so the log shows whether the verdict follows position.

**"Leave as is" is always an option.** Either track may answer that nothing should change, the judge can choose it, and the chooser can pick it. A leave is recorded with its reason like any other choice.

**The verdict is advice.** The chooser sees the probabilities, the confidence, whether the verdict is clear, and three rubric scores per proposal. Then it chooses. An agent that chooses must state its reason, and the code refuses a choice without one.

**The chooser is a setting.** `human` asks through AskUserQuestion. `agent` lets the session decide. `handoff` stops after the card so another agent or a pipeline can call `choose`. `auto` asks a person when one can be asked. The same four calls exist as MCP tools and as a command line, so an agent outside Claude Code can run the whole decision.

**The record is the eval set.** `decisions.jsonl` holds, per choice: smells, both techniques, order, probabilities, confidence, scores, who chose what and why, and the test result. From it:
- how often the chooser follows Jev, overall and when the verdict was clear
- whether the verdict goes to the proposal shown first
- which open-track techniques keep winning: candidates for the catalog
- which `other:` smells keep turning up: candidates for the vocabulary

**Active work gets a note, not an interruption.** After an edit, a hook measures the function that was touched. Python comes from the syntax tree; brace languages from text with strings and comments blanked. Above the thresholds it adds one line to Claude's context: finish the step, then offer the skill. Once per function, three per session, never in a subagent, never blocking.

**No dependencies.** Python 3.11 standard library only. Jev is called over plain HTTP. A test sends the same question through this adapter and through `typesafe-sdk` 0.7.6 to a local endpoint and compares the two request bodies.

**Without a key it still runs.** The entry is picked by smell weight, and a `blind-judge` agent answers the same typed questions. Its answers carry no probabilities, the card says so, and the log marks the decision `calibrated: false`.

## What Jev sees

For the entry pick: language, unit name, task in one sentence, the unit's code with line numbers, the smells with their quotes, and each candidate's one-line summary.

For the judgment: the same, plus both proposals without their source, and any argument a track gave for leaving the code. Code longer than 24,000 characters of state is cut in the middle.

## Plugin layout

```
.claude-plugin/plugin.json       manifest
.claude-plugin/marketplace.json  the folder doubles as a local marketplace
.mcp.json                        core server: open_case, judge_case, choose, close_case, decision_log
skills/smell/SKILL.md            the six steps
skills/log/SKILL.md              reads the decision log
agents/open-track.md             free proposal, read-only
agents/by-the-book.md            one card, read-only
agents/blind-judge.md            stands in for Jev
hooks/hooks.json                 PostToolUse on Edit, Write, MultiEdit
catalog/catalog.toml             14 smells, 9 entries
catalog/cards/*.md               fits when, steps, traps, done when
lib/crossroads/                  pure: ground, tracks, judge, card, stats, measure, nudge
                                 shell: api, jev, store, config
scripts/                         mcp_server.py, crossroads.py, nudge.py
tests/                           57 tests, no network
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

**Verified**

- 57 tests, no network: grounding, mapping, the entry pick, the proposal form, blindness, order, the verdict rules, merging, the card, every gate in the four calls, the log statistics, the measure for Python, TypeScript, C# and Go, the hook script as a subprocess, and the MCP server as a subprocess.
- The Jev adapter and `typesafe-sdk` 0.7.6 send the same request body to a local System One endpoint. Retries on 503, a hard stop on 401, and a missing or mistyped answer are tested.
- The MCP server completes a handshake, tool listing and tool calls with the official `mcp` Python client 2.3.0.
- `claude plugin validate --strict` passes on Claude Code 2.1.332. A marketplace install loads 2 skills, 3 agents, 1 hook and 1 MCP server, at about 400 tokens always-on.
- A full open → judge → choose → close run through the command line on a sample file.

**Not verified**

- No live Claude Code session has run the skill. The workspace it was built in could not authenticate one. The skill text, the three agent prompts and the hook's note are untested for behaviour.
- No call has reached the live Jev API. The questions and every threshold are untuned.

## Assumptions to check

- **The catalog.** The 14 smells and 9 entries follow the triage pipeline's smell table. The cards were written for this plugin, because the triage `catalog/` folder was not readable from where this was built. Point `[catalog] dir` at your own folder to replace them.
- **Jev judging its own pick.** Jev chose the catalog entry and then judges a proposal built on it. The judgment is blind to source, but a preference for its own pick cannot be ruled out. The log's share of catalog verdicts, next to how often the chooser follows them, is the check.
- **Thresholds.** 0.6 confidence, 0.15 margin, 0.8 for "same change", and the nudge's 15 / 5 / 80 are starting values.
- **Jev context size.** 24,000 characters is the same guess as in whittle.
- **Plugin MCP tool names.** The skill pre-approves `mcp__plugin_crossroads_core__*`, the form the Claude Code documentation gives as of November 2026.
- **`python3` is 3.11 or later** where Claude Code starts the server and the hook.
- **The key.** `TYPESAFE_API_KEY` comes from the environment. Plugin `userConfig` could hold it in the keychain, but what an unset option does to a stdio server's environment is not documented, so it was left out.

## Next steps

1. Run `/crossroads:smell` on three functions you already have an opinion about, without a key. Read the two proposals before the card.
2. Set the key and run the same three. Compare Jev's verdict with the stand-in's.
3. After ten decisions, read `/crossroads:log`. Tune the thresholds only from there.
4. Replace the cards with the triage catalog's own playbooks.
5. Add an open-track technique to the catalog once it has won three times.
6. Wire `--chooser handoff` into the night runner, so an unattended run leaves a card instead of a refactoring.
