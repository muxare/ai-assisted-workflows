---
name: smell
description: Decide what to do about a code smell in one function or class. Two proposals are written in parallel, one from the fixed catalog and one from open knowledge, Jev judges them blind, and the user (a person or an agent) chooses before any code changes. Use when the user asks what to do about smelly or hard-to-follow code, asks for a refactoring suggestion or a second opinion on one, says "crossroads" or "smell", or when a crossroads note has pointed at a unit and the task is at a stopping point.
argument-hint: "[path[:symbol]] [--chooser human|agent|handoff]"
allowed-tools: mcp__plugin_crossroads_core__vocabulary mcp__plugin_crossroads_core__open_case mcp__plugin_crossroads_core__judge_case mcp__plugin_crossroads_core__choose mcp__plugin_crossroads_core__close_case mcp__plugin_crossroads_core__decision_log
---

# Crossroads: one smell, two proposals, one choice

Target: $ARGUMENTS

Run the six steps in order. Change no code before step 5 returns a brief.

## 1. Observe

Take the target from the arguments. With no arguments, use the function or class the task is in now. One unit per run.

Call `vocabulary` with the unit's file. It returns the smell ids for the file's language, each with the cue that says when it applies; read the cues there. If it returns an error, report it and stop: without the cues the smells cannot be named.

Read the unit. List at most four smells you can see in it. For each one give:

- `id`: an id from the `vocabulary` result. For a smell that is not listed, use `other:<kebab-name>`, for example `other:feature-envy` or `other:primitive-obsession`.
- `quote`: one line copied exactly from the unit. A quote that is not in the file is dropped.
- `note`: what the smell costs here, in one sentence.

If you see no smell, say so and stop. Do not invent one to keep the run going.

## 2. Open the case

Call `open_case` with the file, the unit name, the line range, the smells, and one sentence on the task in progress.

- `nothing_grounded`: tell the user no smell could be verified, and stop.
- `open`: keep `case_id`, `briefs` and `chooser`.

## 3. Write the two proposals, in parallel

Start both agents in one message, in the foreground, and wait for both results:

- `crossroads:open-track` with `briefs.open` as the whole prompt.
- `crossroads:by-the-book` with `briefs.catalog` as the whole prompt. Skip it when `briefs.catalog` is null.

Pass each brief verbatim. Add no opinion of your own. Tell neither agent that the other exists or what the catalog picked. Each returns one JSON object.

Here is the catch: if you cannot start agents (you are one yourself), write the open proposal first, from `briefs.open` alone, and only then the catalog one. Pass `independent: false` in step 4.

## 4. Judge

Call `judge_case` with `case_id`, `open_proposal` and `catalog_proposal`, each exactly as the agent returned it.

- `error` with `problems`: fix what is listed (ask the same agent again if content is missing) and call again.
- `needs_answers`: no Jev key is set. Start `crossroads:blind-judge` with `packet` as the whole prompt. Do not tell it which proposal came from which track. Call `judge_case` again with `case_id` and its `answers`.
- `judged`: go on.

## 5. Let the chooser choose

Show `card` exactly as returned. Do not summarise it, reorder it or add a recommendation of your own.

Who chooses comes from `--chooser` in the arguments, else from `chooser` in the result:

- `human`: ask with AskUserQuestion. Use each option's `label` and `description` as given, in the given order. If the option they pick has `overrides_clear_verdict: true`, ask once more with AskUserQuestion: say that they went against a clear verdict and ask for an optional one-line reason, with the options "No reason" and "Gut feeling" (the tool needs two). They type a reason through Other. Add no recommendation. Do not ask when the verdict was a close call or they followed it.
- `agent`: you choose. The verdict is advice, not an order. Weigh it against the task in progress, the size of the change and what the tests cover. State your reason in one sentence.
- `handoff`: print the card, the option ids and the `case_id`, and stop. Another agent or person calls `choose` later.
- `auto`: `human` when AskUserQuestion is available and a person is in the session; `agent` in a headless run or when you were told to work without asking.

Call `choose` with the option `id`, `by` (`human` or `agent`) and the reason. For a human, the reason is whatever they said or typed, "gut feeling" for that option, or empty.

## 6. Carry it out and close

- `closed` (the pick was `leave`): say it is recorded, and go back to the task.
- `chosen`: follow `brief`. Run the tests before the first edit and after the last. Touch only the files it lists.

Then call `close_case` with `outcome` (`applied`, `reverted` or `abandoned`) and `tests` (`pass`, `fail` or `none`). If the tests fail and one repair does not fix them, revert and close with `reverted`.

Report in three lines: what was chosen and by whom, what changed, and the test result.

## Rules

- The catalog track and the open track must not see each other's work before the judgment.
- The judge never learns which proposal came from which track.
- Never call `choose` for a human who has not answered.
- Do not start a second case for the same unit in one session unless the user asks.
