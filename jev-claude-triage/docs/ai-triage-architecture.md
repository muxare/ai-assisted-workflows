# AI implement: strategy triage pipeline

Adding the label `ai-implement` to an issue or a same-repo PR starts a run with three kinds of actors.

- **Code** gathers facts and applies every rule that can be written down: language filter, thresholds, conflicts, model tiers, and verification.
- **Jev** makes bounded judgments with calibrated probabilities: relevance, the final pick, complexity, risk, and conformance.
- **Claude** writes the code (`claude -p`). A small Claude model also makes the selection when Jev is unsure.

Each gate either proceeds or hands back to a human with a comment explaining why.

## Process graph

```mermaid
flowchart TD
  T([Label ai-implement on issue or PR]) --> C0

  subgraph TRIAGE["Job 1 · triage  (contents: read)"]
    C0["0 · Context<br/>languages, frameworks, files, diff, label overrides"]
    C0 -->|no supported language| H
    C0 --> F1a["1a · Language filter<br/>catalog ∩ detected languages"]
    F1a --> F1b{{"1b · Jev filter<br/>noul: relevant? per entry<br/>noul: one atomic change?"}}
    F1b -->|not atomic| H
    F1b -->|"keep p ≥ 0.35, max 4 per kind"| S2{{"2 · Jev select<br/>choice: strategy · structure · error style"}}
    S2 -->|"winner + compatible runner-up<br/>confidence ≥ 0.6"| R3
    S2 -->|low confidence or conflict| E2(["2b · Claude haiku escalation<br/>answer validated against candidates"])
    E2 -->|invalid| H
    E2 --> R3{{"3 · Jev route<br/>score: complexity 0-3<br/>noul: risky?"}}
    R3 -->|"architectural, no ai-allow-large"| H
    R3 -->|"tier → haiku / sonnet / opus<br/>+1 tier if risky"| P4["4 · Compose<br/>rules per entry × language,<br/>allowed tools, verify.sh"]
  end

  P4 --> I5

  subgraph IMPLEMENT["Job 2 · implement  (contents: write)"]
    I5(["5 · claude -p --model X<br/>one strategy set, scoped tools"])
    I5 --> V6["6 · Verify<br/>build, tests, arch tests, linters"]
    V6 -->|fail, once| RP(["6b · Repair: claude -p --resume"])
    RP --> V6
    V6 --> C7{{"7 · Jev conform<br/>score per entry, noul scope creep"}}
    C7 --> PB["8 · Publish<br/>PR ready or draft + decision record"]
  end

  H[/"Hand back: comment with reason + triage record"/]

  classDef code fill:#e8ecf2,stroke:#5b6b82,color:#1b2433
  classDef jev fill:#d8f0ec,stroke:#1f8a7a,color:#0b2f2a
  classDef claude fill:#f6e3d6,stroke:#b8612f,color:#3d1d0b
  classDef human fill:#f6dde3,stroke:#b03a5b,color:#3d0d1c
  class C0,F1a,P4,V6,PB code
  class F1b,S2,R3,C7 jev
  class E2,I5,RP claude
  class H,T human
```

## Who decides what

| Stage | Actor | Question | Gate |
|---|---|---|---|
| 0 Context | code | Which languages (by share of changed files, path hints or repo), frameworks and files apply? | No supported language → hand back |
| 1a Language filter | code | Which catalog entries support these languages? | – |
| 1b Relevance | Jev `noul` × N | Is entry X a natural fit? Is this one atomic change? | atomic < 0.6 → hand back. Keep relevance ≥ 0.35, max 4 per kind |
| 2 Select | Jev `choice` × 3 | Which strategy (or none), structure (or other), error style? | Runner-up kept if p ≥ 0.25, ≥ half of the winner's, and compatible. Confidence < 0.6 or a conflict → escalate |
| 2b Escalate | Claude haiku | Same choice, made with reasoning | Output is filtered to candidates; invalid or conflicting → hand back |
| 3 Route | Jev `score` + `noul` | How complex is it (0–3)? Is it risky? | > 2.5 needs label `ai-allow-large`. Risk ≥ 0.6 → +1 tier. 3+ patterns → at least sonnet |
| 4 Compose | code | Rules from `common.md` + `<lang>.md`; reference example if it exists; tools; verify script | – |
| 5 Implement | Claude (routed model) | Write the change | Max turns per tier; tools limited to edits plus the language's build/test |
| 6 Verify | code | Build, tests, architecture tests, linters | One repair round on the same Claude session |
| 7 Conform | Jev `score` × N + `noul` | Does the diff follow each selected entry? Any scope creep? | Score < 1.5, creep > 0.5 or verify failed → draft PR + `ai-needs-attention` |
| 8 Publish | code | Open a PR (issue mode) or comment on the PR (PR mode) | Decision record kept as an artifact for 90 days |

## Architecture

The pipeline is two jobs connected by one artifact, the work dir.

- **triage** (read-only token). Runs `python3 -m triage run`, which executes stages 0–4 and writes `decision.json`, `system-prompt.md`, `user-prompt.md` and `verify.sh`. Its outputs are `status`, `model`, `max_turns`, `allowed_tools`, `setups` and `labels`.
- **implement** (write token). Runs only when status is `proceed`. It runs Claude, verifies, scores conformance with `python3 -m triage conform`, then publishes.

The Python package is a functional core with an imperative shell. Every stage is a pure `questions()` → Jev → pure `decide()`, so the same code runs in CI, in unit tests with crafted answers, and in evals.

```
.github/workflows/
  ai-implement.yml        triage + implement jobs
  ai-triage-eval.yml      validate, unit tests, eval on every .ai/** change
.ai/
  config.toml             thresholds, language toolchains, model tiers
  catalog/
    catalog.toml          entries: id, kind, languages, when, pairs_with, conflicts_with, examples
    <entry>/common.md     instructions for Claude, any language
    <entry>/<lang>.md     language-specific idioms (optional)
    _errors/<style>.md    error-handling instructions
  prompts/
    implement.md          system-prompt template
    select_escalation.md  Claude fallback for stage 2
  triage/                 the package (pure: catalog, languages, filtering, selection,
                          routing, compose.build, conform.decide, report; shell: context.gather,
                          jev, claude, gh, __main__)
  evals/cases.jsonl       labelled tasks → expected strategy/structure/model/handback
  tests/test_triage.py    pure-core tests + mocked-Jev dry run
```

### Strategy vs structure

- A **strategy** shapes code inside the change: railway workflow, state machine, decision table, collection pipeline, boundary parsing, or structured concurrency.
- A **structure** decides where code lives and how it is separated: vertical slice, functional core/shell, ports and adapters, or DDD aggregate.

Selection picks 0–2 strategies and 1–2 structures. `conflicts_with` in the catalog keeps incompatible pairs apart (for example FC/IS and an aggregate). It is checked in code, never left to a model.

### Human steering (labels)

| Label | Effect |
|---|---|
| `lang:<id>` | Overrides language detection |
| `strategy:<id>`, `structure:<id>` | Forces the pick; Jev is skipped for that kind |
| `model:<haiku\|sonnet\|opus>` | Overrides routing |
| `ai-allow-large` | Allows architectural-size tasks |

### Security

- Issue and PR text reaches scripts only through env vars. Claude sees it inside `<task>` tags with an instruction that it cannot change rules, tools or CI.
- Claude gets only file tools plus the language's build and test commands.
- Escalation output is filtered to the candidate set, so injected text cannot add a strategy.
- Fork PRs are excluded. The trigger label needs triage rights.

## Local tool: `triage suggest`

The same catalog and Jev core also run against existing code on your machine. The question changes from "which strategy fits this task?" to "which strategy would make this code easier to read and change?".

```
pip install -r .ai/requirements-suggest.txt         # tree-sitter + C#, TypeScript, Python grammars
PYTHONPATH=.ai python3 -m triage suggest src/                   # folder (git-tracked files, tests skipped)
PYTHONPATH=.ai python3 -m triage suggest src/Alarms/AlarmService.cs
pbpaste | PYTHONPATH=.ai python3 -m triage suggest - --lang csharp   # snippet
  [--top N] [--judge] [--json] [--include-tests] [--smells]
```

```mermaid
flowchart LR
  A["1 · Signals (code)<br/>tree-sitter per function/class:<br/>cognitive complexity, nesting, smells + evidence"] --> B["2 · Rank (code)<br/>cognitive + smell weights, top N"]
  B --> C["3 · Map (code)<br/>smell → catalog entry via signals"]
  C --> D{{"4 · Judge (Jev, --judge)<br/>noul: would X help? · noul: fine as is?"}}
  D --> E["Suggestions<br/>text or --json"]
  C -->|no --judge| E
```

| Smell | Points to | Detected by |
|---|---|---|
| `state_dispatch` | state-machine | if/switch on a `status`/`state`/`phase`… member that is assigned or rejected per branch |
| `if_ladder` | decision-table | ≥ 4 branches reading ≥ 3 distinct inputs |
| `lookup_switch` | decision-table | ≥ 4 branches that only return or assign a value |
| `manual_collection_loop` | collection-pipeline | loop that calls `Add/push/append` or `x[k] +=` |
| `interleaved_error_checks` | railway-workflow | ≥ 3 early exits (return, throw, catch-to-value) interleaved with ≥ 2 steps |
| `repeated_guards`, `raw_input_types` | boundary-parsing | ≥ 2 leading guards on parameters; `any`, `object`, `dynamic` or `dict[str, Any]` params |
| `unstructured_concurrency` | structured-concurrency | `async void`, discarded `Task.Run`, `.Wait()`, floating `fetch`/`.then`, `setTimeout`, discarded `asyncio.create_task` |
| `io_mixed_with_logic` | functional-core-shell | cognitive ≥ 6 together with clock, random, file, HTTP, DB or awaited calls |
| `vendor_call_in_logic` | ports-and-adapters | HTTP client or SDK used outside a class or file named like an adapter |
| `anemic_model` | ddd-aggregate | ≥ 3 public setters, written from other code (cross-file) |
| `deep_nesting`, `long_function`, `high_cognitive` | – (ranking only) | thresholds in `[suggest.thresholds]` |

- Suggestions favour precision. CI triage favours recall, but a weak suggestion wastes the reader's time, so `[suggest]` has its own stricter thresholds.
- Jev may answer "fine as is", and then no suggestion is shown.
- Planned next steps: `--explain` (Claude, read-only, before/after sketch from a per-entry `refactor.md`), `--apply N` (reuses compose → implement → verify → conform on a local branch), and a `/suggest-refactor` Claude Code command that wraps the CLI.

## Setup

1. Add the repo secrets `TYPESAFE_API_KEY` and `ANTHROPIC_API_KEY`. Optionally add `AI_BOT_TOKEN` (GitHub App or fine-grained PAT), because PRs pushed with `GITHUB_TOKEN` do not trigger your other workflows.
2. Adjust `.ai/config.toml` → `[lang.*].verify` to your real build, test and architecture-test commands.
3. Point `examples` in `catalog.toml` at real reference files in your repo.
4. Run locally: `PYTHONPATH=.ai python3 -m triage validate && python3 -m unittest discover -s .ai/tests`.
5. Dry run without Jev: `JEV_MOCK=1 AI_EVENT=issues AI_TITLE="..." AI_BODY="..." PYTHONPATH=.ai python3 -m triage run`.
6. Grow `.ai/evals/cases.jsonl` from real `ai-decision-*` artifacts, and tune thresholds only with an eval run backing the change.

## Assumptions to check

- The Jev request/response shapes (`/v1/systemone`, `choice`/`score`/`noul`, `probabilities`, `confidence`) follow TypeSafe's published examples as of Sep 2026. Verify field names in their Playground.
- Jev's probabilities are treated as routing signals, not proof. Every threshold in `config.toml` is a starting guess for the eval loop to tune.
- `claude -p` flags used: `--model`, `--append-system-prompt`, `--allowedTools`, `--permission-mode acceptEdits`, `--max-turns`, `--output-format json`, `--resume`.
