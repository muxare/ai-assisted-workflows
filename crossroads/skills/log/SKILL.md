---
name: log
description: Show what the recorded crossroads decisions say - which track gets picked, how often the chooser follows Jev, whether the verdict favours the proposal shown first, and where the open track wins. Use when the user asks for crossroads statistics, the decision log, or which refactorings the catalog is missing.
argument-hint: "[how many recent decisions]"
disable-model-invocation: true
allowed-tools: mcp__plugin_crossroads_core__decision_log
---

Call `decision_log` with `last` set to $ARGUMENTS when a number is given, else 5.

Show `text` as returned, then the recent decisions as a short table: date, unit, verdict, pick, chosen by.

Then add at most three observations, each tied to a number in the summary:

- An open-track technique that has won twice or more is a candidate for the catalog. Name it.
- A smell under `smells_outside_catalog` seen twice or more is a candidate for the vocabulary. Name it.
- If the verdict went to the proposal shown first in clearly more or fewer than half the cases, and there are ten or more cases, say the judge may have a position bias.

With fewer than five decisions, say the log is too short to read anything from, and skip the observations.
