# crossroads survey: from the architecture down to the smell

A design sketch, written on 2026-11-30 and approved as the direction on the same day. The design is expected to change as each phase produces evidence; changes are recorded here, where the claims are made. Nothing here is built. It describes a second mode for the crossroads plugin that starts from the whole repository instead of one unit, and ends with an ordered list of work that moves the code toward a better architecture one safe step at a time.

## The problem

crossroads answers one question well: what to do about the smell in this function. It does not answer the questions that come before it. Which function is worth the effort? Is this module going to survive the next six months, or is polishing it wasted work? In which order should the changes land so that each one leaves the system working and the next one easier?

Those questions are answered from the outside in. A person who knows a codebase well does not start at a function. They start with the shape of the system: what is deployed, what depends on what, where the business rules live and where they leak. They form a picture of where the architecture should go, and only then decide which modules, which types and finally which functions to change, and in which order. The survey mode is that process made explicit, with the same discipline crossroads already applies to a single unit: every claim is grounded in evidence that code can check, proposals are compared rather than taken on faith, and a person or an agent chooses before anything changes.

## The idea in one paragraph

The survey walks down four levels of granularity: system, component, module boundary, and unit. At each level code measures the facts and turns them into candidate findings, Jev decides which candidates are real, how much they matter and which pattern fits, Claude writes prose only where a decision needs words, and the chooser approves one target picture before the survey goes a level deeper. Jev makes most of the decisions; Claude is used sparingly and on purpose (see "Jev as the main decider" below). The approved picture at one level scopes the next: a component that the target picture dissolves is not surveyed for unit smells, and a boundary that is about to move decides which functions matter. The output is a roadmap, a dependency-ordered list of work items, each small enough to land as one change with the tests green. Items at the unit level are handed to the existing `/crossroads:smell` flow, so the survey does not replace crossroads but feeds it.

## The four levels

**Level 0, the system.** What are the deployable pieces, the data stores, the external services, and the entry points? Code extracts these from build files (`*.csproj`, `package.json`, `go.mod`, `pyproject.toml`), container and deployment manifests, and configuration. Claude reads the extracted facts and a handful of entry points, and describes the architecture as it is: a layered monolith, a set of services sharing a database, a modular monolith with leaky modules. Typical findings at this level are a shared database between two services, a cycle between deployables, or business logic inside an API gateway.

**Level 1, the components.** Inside each deployable, what are the main parts and what does each own? Code builds the dependency graph between top-level packages, namespaces or folders from import statements, and computes the facts that matter for structure: cycles, fan-in and fan-out, and Robert Martin's instability and abstractness per component. Claude names the components by responsibility, not by folder, and points out where a responsibility is split across components or where one component holds two. Typical findings are a domain package that imports the web framework, a "utils" component that everything depends on, or two components that only make sense together.

**Level 2, the module boundaries.** Within a component, which types form its public surface, which are internal, and where does the boundary leak? Code lists the types each module exposes and which of them other modules actually use, and joins this with git history to find hotspots: files that change often and are complex, in the sense of Adam Tornhill's churn-times-complexity measure. Typical findings are an anemic model whose rules live in three services, a vendor SDK used directly by business logic, or a type that every change touches.

**Level 3, the units.** Functions and classes inside the modules that the level above marked as worth changing. This is the level crossroads already handles. The survey does not run full cases here; it ranks candidate units with the existing `measure` code and the hotspot data, and lists them as roadmap items that will each become a `/crossroads:smell` case when someone picks them up.

The levels are not meant to be complete descriptions. Each level only has to be detailed enough to decide what the next level should look at. A survey that stops at level 1 is still useful: it produces a target picture and a short list of structural moves.

## The loop at each level

Every level runs the same steps, adapted from a crossroads case to a larger object. The marks in brackets say who acts.

1. **Facts** (code). Code extracts measured facts for the level: the build graph, the import graph, the metrics, the hotspots. No model is involved. The facts are written to a file and are the only thing a finding may cite as evidence.
2. **Candidate findings** (code). Rule-based detectors run over the facts and produce candidate findings, each tied to fact ids: a dependency cycle, a domain package importing a web or database framework, a component with high fan-in and high instability, a shared data store between deployables, a type that changes in most commits, a vendor SDK imported outside an adapter folder. Detectors over-report on purpose. They are cheap and testable, and the next step filters them. The detector rules live in an architecture catalog next to the smell vocabulary, so they are data, not code.
3. **Confirm and weigh** (Jev). For each candidate, Jev answers a `noul` question ("is this a real architectural problem, given this evidence and this component's role?") and a `score` question for how much it costs. Candidates below a probability threshold are dropped. Ones in the uncertain band go to step 4.
4. **Fill the gaps** (Claude, bounded). A surveyor agent gets the uncertain candidates and a small file budget, and may add at most a few findings that no detector caught, each citing fact ids. Code grounds those citations as in crossroads today, and Jev confirms and weighs the additions with the same questions as in step 3. Claude never decides on its own whether a finding counts.
5. **Decide the target** (Jev). Jev picks the target per part, one `choice` question at a time: keep, reshape or dissolve for each component or module; then, for each part marked reshape, which catalog pattern fits (layered, hexagonal, modular monolith with enforced boundaries, vertical slices, extract a bounded context, anti-corruption layer, strangler fig) or none.
6. **Open track only when needed** (Claude, then Jev). When Jev answers "none fits", or its confidence is below the threshold, an open-track agent writes one free proposal for that part. Jev then judges it blind against the catalog proposal, as in a crossroads case. Where Jev is confident, no open track runs.
7. **Describe** (Claude, once). Claude writes the target picture for the level as prose and a diagram, from Jev's decisions. It may not change them. Where it disagrees, it says so in a marked note that the chooser sees.
8. **Choose** (person or agent). The chooser approves the picture, overrides single decisions, or stops the survey here. This is a gate: nothing below this level is surveyed against a picture nobody agreed to.

The approved picture then scopes the next level. It marks each component or module as *keep*, *reshape* or *dissolve*. Only *keep* and *reshape* are surveyed further, and the findings at the next level are read against the target: a smell that the target picture would remove anyway becomes a note on a structural item, not a work item of its own.

## Jev as the main decider

The survey is designed to put most decisions on Jev and keep Claude for the two things Jev cannot do: read files freely and write prose. There are three reasons for this.

The first is calibration. Jev answers with probabilities, so every decision in the survey carries a confidence, and the thresholds that drop, escalate or accept a decision are explicit and can be tuned from the record. A finding Claude writes is a claim; a finding Jev confirms is a claim with a number on it.

The second is consistency. The same evidence asked the same typed question should get the same answer across runs and across repositories. That makes surveys comparable, and it makes the record usable as an eval set: a threshold that is too loose shows up as dropped roadmap items.

The third is cost and focus. Jev's questions are small and typed. Claude's contexts are large and open-ended. Using Claude only where Jev is uncertain or where words are needed keeps a survey of a large repository affordable.

Jev has three question types: `noul` (the probability that a statement is true), `choice` (one option from a list, with a probability per option) and `score` (a value on a legend, with a confidence). Every Jev decision in the survey is one of these. The table lists them by step.

| Step | Question | Type | What the answer does |
|---|---|---|---|
| Confirm a candidate | Is this a real problem given the evidence and the part's role? | `noul` | Below 0.3 dropped, 0.3–0.7 to Claude for a second look, above 0.7 kept |
| Weigh a finding | How much does it cost to leave as is? | `score` 1–5 | Feeds the order of the roadmap |
| Same problem? | Do these two findings have the same cause? | `noul` | Merges duplicates, also across levels |
| Fate of a part | Keep, reshape or dissolve? | `choice` | Scopes the next level |
| Pattern | Which pattern fits this part, or none? | `choice` | Picks the catalog track; "none" or low confidence starts the open track |
| Judge | Proposal 1, proposal 2, or leave? Plus three scores per proposal | `choice` + `score` | As in crossroads, blind to source |
| Unit ranking | How much does changing this unit advance the target picture? | `score` | Ranks level 3 candidates |
| Safety net needed | Can this move be made safely with the tests as they are? | `noul` | Below threshold adds a safety-net item before the move |
| Item size | Can this item land as one change with green tests? | `noul` | Below threshold makes the planner split it |
| Drift | Has this measured change invalidated this roadmap item? | `noul` | Re-plan trigger after re-survey |

A few things follow from leaning on Jev.

**Questions are per part, not per repository.** Jev's state is capped at about 24,000 characters. Every question carries one part: one component's fact summary, one finding with its evidence, one candidate unit. Code is responsible for building a compact state for each question, and many questions about the same part go in one request.

**Facts carry the weight.** Jev does not read the repository. It sees what code puts in the state: fact summaries, metric values, short excerpts that a detector or Claude pointed at. The quality of the survey therefore depends mostly on the extractors and detectors, which is where engineering effort should go first.

**Claude's calls are counted.** Each survey reports how many Jev questions and how many Claude agent calls it used, and why each Claude call happened (an uncertain candidate, a "none fits" pattern, prose for a picture). If the share of Claude calls grows, the detectors or the catalog are missing something.

**Without a key the shape stays the same.** As in crossroads today, the blind-judge agent answers the same typed questions when no `TYPESAFE_API_KEY` is set. Its answers have no probabilities, so every threshold falls back to a fixed rule, the survey is marked `calibrated: false`, and the report says so. This mode is for trying the survey out, not for relying on it.

## From pictures to a roadmap

When the walk is done, a planning step turns the approved pictures and the confirmed findings into a roadmap. Code builds the items and their dependencies from the pictures and findings, Jev answers the size, safety and cost questions that decide splits and priority, code computes the order, and Claude writes each item's description and "done when" text last.

Each item has a level, a kind, a target, the findings it resolves with their evidence, the items it depends on, a rough size, and a "done when" condition that can be checked. There are four kinds:

- **Safety net.** Characterization tests or a seam that has to exist before something can be moved safely. These come first wherever the tests are thin.
- **Structural move.** A change at level 0 to 2: break a dependency cycle, introduce an interface the domain owns, move a type behind a boundary, split a component.
- **Unit case.** A function or class to run through `/crossroads:smell`, with the target picture attached as context so both tracks propose changes that point the same way.
- **Clean-up.** Deleting what a move has made dead, removing a shim, tightening a boundary rule once nothing violates it.

The ordering follows a few rules, in priority order. A safety net goes before the move it protects. A cycle is broken before either side of it is extracted. A seam goes in before the code behind it is changed. Within those constraints, items are ordered by Jev's cost score times the hotspot weight, so that effort goes first where it pays back soonest. Every item must leave the system building and the tests passing, so a large structural move is split into a strangler sequence: introduce the new path, move callers over in batches, remove the old path.

The roadmap is deliberately biased toward small, reversible steps and toward "leave". A survey that ends in one big redesign has failed; the value is in a sequence that can be stopped after any item with the code better than before.

## Working through the roadmap

A second command picks up the roadmap. It shows the next unblocked item, explains why it is next, and starts the right flow for its kind: a unit case goes into the existing crossroads skill, a structural move gets the same two-track treatment at the scale of a module, and a safety net or clean-up is carried out directly with tests before and after. When an item closes, its outcome is recorded next to the crossroads decisions, and the items that depended on it become available.

After every few items, or on request, the survey re-runs the facts step and compares the measured state with the target pictures. Did the cycle actually disappear? Did instability move in the expected direction? For each remaining item, Jev answers the drift question. Items it flags are re-planned rather than followed blindly. The record of surveys, pictures, items and outcomes becomes an eval set in the same way `decisions.jsonl` is today: which patterns were chosen, which roadmap items were abandoned, how often re-planning changed the order.

## Process graph

```mermaid
flowchart TD
  S([/crossroads:survey path]) --> F0

  subgraph L0["Level 0 · system (one level shown in full; 1 and 2 repeat it)"]
    F0["Facts<br/>build files, manifests, entry points"] --> D0["Detectors<br/>candidate findings"]
    D0 --> J0{{"Jev: confirm + weigh<br/>noul, score"}}
    J0 -->|uncertain| O0(["Claude: second look,<br/>a few extra findings"])
    O0 --> J0
    J0 --> K0{{"Jev: keep / reshape / dissolve,<br/>pattern per part"}}
    K0 -->|none fits or low confidence| X0(["Claude: open track"]) --> JJ0{{"Jev: blind judge"}}
    K0 --> W0(["Claude: describe picture"])
    JJ0 --> W0
    W0 --> C0[/"Choose picture"/]
  end

  C0 -->|keep / reshape| L1["Level 1 · components<br/>import graph, cycles, instability"]
  L1 --> L2["Level 2 · module boundaries<br/>public surface, hotspots from git"]
  L2 --> U3{{"Level 3 · units<br/>Jev scores candidates from measure + hotspots"}}
  U3 --> P["Plan<br/>code builds items · Jev: size, safety, cost · code orders"]
  C0 -->|stop here| P
  P --> R[("roadmap.jsonl")]
  R --> N[/"/crossroads:next"/]
  N -->|unit case| X["/crossroads:smell<br/>with target picture as context"]
  N -->|structural move, safety net, clean-up| Y(["Carry out, tests before and after"])
  X --> Z["Record outcome"]
  Y --> Z
  Z -->|every few items: re-measure, Jev drift check| L1

  classDef code fill:#e8ecf2,stroke:#5b6b82,color:#1b2433
  classDef claude fill:#f6e3d6,stroke:#b8612f,color:#3d1d0b
  classDef jev fill:#d8f0ec,stroke:#1f8a7a,color:#0b2f2a
  classDef human fill:#f6dde3,stroke:#b03a5b,color:#3d0d1c
  class F0,D0,L1,L2,P,Z code
  class O0,X0,W0,Y,X claude
  class J0,K0,JJ0,U3 jev
  class C0,N,S human
```

## How it would fit the plugin

The split between pure code and language model stays the same as in the rest of crossroads.

**Code** gains fact extractors per language for build files and imports (Python from the syntax tree; TypeScript, C# and Go from text, as `measure` already does), graph metrics, a git churn reader, the rule-based detectors that produce candidate findings, a state builder that packs one part's facts into a Jev state under the size cap, the grounding of Claude's extra findings, and the roadmap planner. All of it is testable without a network, with the existing Jev mock standing in.

**New MCP tools**, mirrored on the command line as the existing four are: `open_survey` (extract facts and run the detectors for a level), `confirm_findings` (the Jev confirm and weigh round, returning only the uncertain candidates for Claude), `decide_targets` (fate and pattern per part), `judge_picture`, `approve_picture`, `plan_roadmap`, `next_item` and `close_item`. Each tool that asks Jev batches its questions per part and records every answer with its probabilities.

**New skills**: `/crossroads:survey [path] [--depth system|component|module|unit] [--chooser ...]` for the walk, `/crossroads:next` for working the roadmap, and an extension of `/crossroads:log` that reports on surveys and roadmaps as well as cases.

**Agents.** A surveyor agent, read-only, that only sees the uncertain candidates and a small file budget, and is started only when there are any. At levels 1 and 2 it fans out, one agent per part with uncertain candidates, run in parallel. The open-track agent gains a variant that proposes a target for one part, started only when Jev answers "none fits" or is unsure. A describer writes the picture from Jev's decisions. The blind-judge agent learns the new typed questions so the survey runs without a key.

**The record** lives under `.crossroads/survey/<survey-id>/`: `facts-L<n>.json`, `findings-L<n>.jsonl`, `picture-L<n>.md` for each approved picture, and `roadmap.jsonl`. Like `decisions.jsonl`, it is meant to be committed, so the plan and its history travel with the code.

## Open questions

**Can Jev judge architecture from a summary?** Jev sees only what fits in one state: a part's facts and a few excerpts. Whether that is enough to say "dissolve this component" with a calibrated probability is the main thing to test. The fallback is to ask Jev narrower questions (one dependency edge, one finding) and let code combine the answers, rather than ask it about a whole component at once.

**Detectors are the ceiling.** With Jev filtering, a problem no detector reports only enters through Claude's bounded second look. If the detectors are weak, the survey will be confidently narrow. The count of findings Claude adds, and how many of them Jev confirms, measures this.

**Thresholds.** Every cut-off in the table above is a starting guess, like the ones in crossroads today. They should be tuned from the survey record, not by feel.

**Cost.** A large repository means many Jev questions, though each is small. Claude calls should stay few, because they only happen on uncertainty, on "none fits" and for prose. The facts step and the keep/reshape/dissolve marks keep the walk bounded. A `--depth` flag that stops early is the main control.

**Polyglot and generated code.** Import graphs across languages, and code generated from schemas or protocol definitions, need rules for what counts as a dependency and what is excluded. Monorepos with many deployables may need level 0 to be scoped to one of them.

**Thin tests.** In a codebase with few tests, most early roadmap items will be safety nets. That is correct, but it may make the first survey feel like it produced no refactoring. The report should say so plainly.

**The big-redesign trap.** An architecture picture invites ambition. The planner's rule that every item leaves the system working, and the judge's score for incremental reachability, are the guards against it. Whether they are strong enough is something only real runs will show.

## A possible order of work

The first phase would be facts only: a `crossroads.py survey-facts` command that prints the dependency graph, cycles, instability and hotspots for a repository, with no language model involved. It is useful on its own and is the foundation for everything after it. The second phase adds the detectors and the Jev confirm and weigh round, still without any Claude calls, and prints a list of confirmed findings with probabilities. That alone shows how far Jev gets on facts. The third adds `/crossroads:survey` for levels 0 and 1: Jev's fate and pattern decisions, Claude's second look and description, and the human gate. The fourth adds level 2, level 3 ranking and the roadmap with `/crossroads:next`, handing unit items to the existing skill. The fifth adds re-survey with Jev's drift check, and the open track where the record shows Jev too often answering "none fits".
