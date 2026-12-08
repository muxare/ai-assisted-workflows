# crossroads

A Claude Code plugin for one decision: what to do about a code smell.

For one function or class it produces two proposals in parallel. The **catalog track** applies one entry from a fixed catalog of strategies. The **open track** is Claude with no catalog, proposing whatever it knows to be right. Jev judges the two blind. A chooser, a person or an agent, picks. Code changes only after that.

## Install

Requires Python 3.11 or later as `python3`. No packages to install.

Try it for one session:

```
claude --plugin-dir /path/to/crossroads
```

Install it for every session:

```
claude plugin marketplace add /path/to/crossroads
claude plugin install crossroads@crossroads-local
```

Check the setup from any repository:

```
python3 /path/to/crossroads/scripts/crossroads.py doctor
```

## Set up Jev

Set `TYPESAFE_API_KEY` in the shell that starts Claude Code. `TYPESAFE_BASE_URL` is honoured too.

Without a key the plugin still runs. The catalog entry is then picked by smell weight, and the `blind-judge` agent answers the same questions Jev would. Its verdict carries no probabilities, and the card says so.

## Use

```
/crossroads:smell src/pricing.py:quote
/crossroads:smell src/pricing.py:quote --chooser agent
/crossroads:log
```

Claude also starts the skill on its own when you ask what to do about a piece of smelly code.

### Prompts to try

Two of the test fixtures make a good first target: `Escalate` in `AlarmService.cs` and `advance` in `orders.ts` are small and smelly on purpose. `server.go` is not; it exists for the parser tests. Run this from the plugin folder to see a full case with you as the chooser:

```
/crossroads:smell tests/fixtures/AlarmService.cs:Escalate
```

You do not need the slash command. Plain questions about a unit start the same skill:

```
What should I do about the advance method in tests/fixtures/orders.ts? It feels like it does too much.
```

```
I'm not sure how to refactor quote in src/pricing.py. Can you give me a second opinion before I touch it?
```

To watch Claude choose on its own, and give its reason, hand the choice to the agent:

```
/crossroads:smell tests/fixtures/AlarmService.cs:Escalate --chooser agent
```

To get the card without anyone choosing, for example to paste into a review, stop after the judge:

```
/crossroads:smell src/pricing.py:quote --chooser handoff
```

After a few cases, ask what the record says:

```
/crossroads:log 10
```

What happens:

1. **Observe.** Claude lists the smells it sees, each with an exact line from the unit.
2. **Ground.** Code checks every quote against the file. A smell with no real line behind it is dropped.
3. **Catalog pick.** Code maps the smells to catalog entries. Jev picks one, or none.
4. **Two tracks.** Two agents write one proposal each, in the same form. Neither sees the other.
5. **Judge.** Jev sees the proposals as 1 and 2, with no source. It answers which to carry out or whether to leave the code, whether the two are the same change, and three scores per proposal.
6. **Choose.** You get a card with both proposals, the scores and the verdict. You pick one, or leave the code as it is.
7. **Apply.** Claude carries out the pick, runs the tests and records the outcome.

## Who chooses

| `chooser` | What happens at step 6 |
|---|---|
| `human` | Claude asks you, with the options from the card. |
| `agent` | Claude picks and must give its reason. The verdict is advice. |
| `handoff` | Claude prints the card and the case id and stops. Something else calls `choose`. |
| `auto` (default) | `human` when someone can be asked, `agent` in a headless run. |

Set it per run with `--chooser`, per repository in `.crossroads/config.toml`, or with `CROSSROADS_CHOOSER`.

For an agent outside Claude Code, the same four calls exist as a command line:

```
python3 scripts/crossroads.py open   --json case.json
python3 scripts/crossroads.py judge  --json proposals.json
python3 scripts/crossroads.py choose --case ID --pick open --by agent --reason "..."
python3 scripts/crossroads.py close  --case ID --outcome applied --tests pass
```

## The note after an edit

When Claude edits a function that measures as hard to follow, a hook adds one note to Claude's context. The note says to finish the current step and then offer `/crossroads:smell` for that function. It never blocks an edit, fires once per function per session, and at most three times per session. Turn it off with `mode = "off"` under `[nudge]`, or `CROSSROADS_NUDGE=off`.

You also see one line each time crossroads asks someone something. A hook prints it before a crossroads agent starts (for example ``crossroads: asking Claude (by the book) to apply "Decision table" to `quote`.``). It prints another after `open_case` or `judge_case` has called Jev itself (for example ``crossroads: asked Jev which of two unnamed proposals for `quote` to carry out, or to leave it as it is.``). The line goes to you, not to Claude's context. Turn it off with `CROSSROADS_ANNOUNCE=off`.

## The record

Every choice is appended to `.crossroads/decisions.jsonl` in the repository: the smells, both techniques, the order the judge saw them in, the probabilities, who chose what and why, whether the choice went against a clear verdict, and the test result. When a person goes against a clear verdict, the skill asks for an optional one-line reason, because those overrides are the only outside check on the judge. Commit that file. `/crossroads:log` reads it and reports:

- how often the chooser follows the verdict, and how many of a person's overrides of a clear verdict carry a reason (an agent must always give one, so its overrides are left out)
- whether the verdict favours the proposal shown first
- which open-track techniques keep winning, which are candidates for the catalog
- which smells outside the vocabulary keep turning up

## Night run

`scripts/night.py` uses the plugin unattended. Started once an hour during the night, it takes one hot unit from the survey's hotspots, runs `claude -p "/crossroads:smell <file>:<unit> --chooser agent"` in a fresh worktree of the default branch, checks the result itself and opens a **draft** pull request when the case was applied, the tests pass in the runner's own run as well, and nothing under `.github/`, CI configuration or `.crossroads/` changed. It never merges and never pushes anything but its own `night/crossroads-*` branch; closing the pull request is how a decision is rejected.

```sh
cp night.example.toml ~/.crossroads/night.toml                 # then edit the [[repos]] entries
python3 scripts/night.py next-unit --repo ~/source/repos/relai-board --all   # what a run would take, read-only
python3 scripts/night.py run --dry-run                           # everything locally, the commit included; nothing pushed
python3 scripts/night.py run                                     # one live run: push and a draft pull request
python3 scripts/night.py launchd > ~/Library/LaunchAgents/local.crossroads.night.plist
launchctl load ~/Library/LaunchAgents/local.crossroads.night.plist   # every hour from 01:05 to 06:05
```

The session runs with `--permission-mode dontAsk` and may use only the read and edit tools, subagents, the crossroads tools and the configured test command. Each run writes to `~/.crossroads/night/<repo>/`: `ledger.jsonl` (one line per run), `runs/<night>.md` (a table to read in the morning), `cases/` (the case files) and `work/` (kept worktrees and the session output). Night decisions stay out of the repository's `.crossroads/decisions.jsonl`, so parallel pull requests do not conflict there; the pull request body carries the card, the choice and its reason. A run does nothing while another holds the lock, once `max_per_night` or `max_open_prs` is reached, or after `max_failures_in_a_row` failures that night. The launchd job inherits no shell profile, so `launchd` writes the current `PATH` into the plist; set `TYPESAFE_API_KEY` under `EnvironmentVariables` there if Jev should judge, or the blind-judge stand-in does. The Mac must be awake.

## Survey facts

`python3 scripts/crossroads.py survey-facts` is the first step toward the survey mode: it collects facts and judges nothing. It lists the files git tracks in the project (or walks the folder when it is not a repository), skips the globs under `[survey] exclude`, and extracts imports for Python, TypeScript and JavaScript, C# and Go. From those it builds the component graph with its cycles and, per component, fan-in, fan-out, instability, abstractness and distance from the main sequence. It reads deployables, data stores, external services and entry points from build and deploy files, and churn and co-change from one pass over `git log`. Hotspots are churn times cognitive complexity, ranked within each language only, because Python's complexity comes from the syntax tree and the other languages' from text. It also reports, per language, how many imports resolved, so a language whose imports mostly fail to resolve can be left out of the picture.

A component is the first `component_depth` folders below a source root: a C# project, a Go module, a workspace package, a Python package root, `src/`, or the repository root. When one top-level folder holds at least `split_share` (0.7 by default) of the production files under an unlabelled source root, trivial files directly in the root (`__init__.py`, `index.*`, `main.go`) not counted, components are taken one level below that folder while its siblings stay whole. A project with one dominant package beside `notebooks/` and `scripts/` therefore does not collapse into three components: `src/shop/domain/order.py` is `shop/domain`, and a module directly in the package, such as `lib/crossroads/facts.py`, is `crossroads/facts`. A larger `component_depth` adds levels below that. Labelled roots (a C# project, a Go module, a workspace package) are never split, because their name already stands for one unit; a repository that wants its projects cut finer sets `component_depth = 2` under `[survey]` in its own `.crossroads/config.toml`.

Abstractness counts abstract types over all types per component. A TypeScript interface counts as abstract only when it is a behaviour contract: it declares a method, call or construct signature, or all its members are function-typed. A props or data-shape interface, callbacks included, does not, so React code is not read as abstract.

Every fact has an id built from its content (`L1:cycle:api+domain`, `L2:hotspot:src/orders.py`), so the same repository state gives the same ids. The facts are written to `.crossroads/survey/<survey-id>/facts-L0.json`, `facts-L1.json` and `facts-L2.json`. Pass `--no-write` to only print, and `--json` for the whole result instead of the summary. Test files count toward import resolution but are kept out of the component graph and the hotspots. Nothing leaves the machine.

## Configure

Defaults are in `config.toml`. Override any key in `<repo>/.crossroads/config.toml`.

The catalog is data: `catalog/catalog.toml` holds the smell vocabulary and the entries, and `catalog/cards/<entry>.md` holds each entry's playbook. To use your own, point `[catalog] dir` at a folder in the repository with the same layout.

## Layout

```
.claude-plugin/plugin.json     manifest
.claude-plugin/marketplace.json  lets the folder be added as a local marketplace
.mcp.json                      the core server: vocabulary, open_case, judge_case, choose, close_case, decision_log
skills/smell, skills/log       the two commands
agents/                        open-track, by-the-book, blind-judge
hooks/hooks.json               the note after an edit, the line when Jev or an agent is asked
catalog/                       20 smells, 15 entries, one card per entry
lib/crossroads/                pure: ground, tracks, judge, multicall, card, stats, measure, nudge, announce, facts, graph, night
                               shell: api, jev, store, config, history, survey
scripts/                       mcp_server.py, crossroads.py, nudge.py, announce.py, jev_probe.py (plan item 5),
                               jev_multicall.py (plan item 9), night.py (plan item 11)
night.example.toml             the night run's configuration, copied to ~/.crossroads/night.toml
tests/                         unit tests and small fixture repositories, no network
```

## Tests

```
python3 -m unittest discover -s tests
```

One test compares the request this plugin sends to Jev with the request `typesafe-sdk` sends. It is skipped when the SDK is not installed.

## Security

- The proposal agents and the judge have read-only tools.
- Files outside the repository are refused. Case ids are checked before they become a path.
- Jev receives the unit's code, the smell quotes and both proposals. Nothing else leaves the machine.
- Source code and proposals are data to the decider. A catalog pick that is not a candidate is discarded, and a verdict that is not an option is an error.
