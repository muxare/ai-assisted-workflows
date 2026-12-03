# crossroads: candidate idioms from the language style guides

This is the reading pass for plan item 10 in `crossroads-plan.md`, done on 2026-12-02. One agent per language read the live style guides and the rule lists of the language's common linters, and kept a rule only when no common linter already flags it, when applying it changes the shape of a function or class and takes judgment, and when none of the nine existing entries already covers it. The same day, after the decisions recorded below, the Python and C# passes were re-run under a narrower reading of the linter filter, and every guide link in all four passes was fetched and checked.

The full output per language, with a draft card for every candidate, the sources and section links, the rules that were rejected and why, and the link checks, is in `style-catalog/python.md`, `style-catalog/typescript.md`, `style-catalog/csharp.md` and `style-catalog/go.md`. This document combines them, says where the passes found the same thing, and proposes the shape the catalog change should take.

Item 10 held everything here out of the live catalog until item 6 had its ten decisions and its note. The note was written on 2026-12-02, and the first TypeScript batch and the fixes to existing entries landed on 2026-12-03, as recorded under "Landed, 2026-12-03" below. Everything not named there is still a draft.

## What the passes found

After the re-run there are twenty-two candidates: eight for Python, four for TypeScript, five for C# and five for Go. Each comes with a new smell, because none of the fourteen existing smell cues describes what the rule reacts to. Roughly 130 rules were rejected, most of them because a linter flags them by default, because the fix is a one-line change that leaves the shape of the unit alone, or because they are formatting and naming. A sixth Go rule, a `context.Context` stored in a struct field, may pass the narrow filter and was flagged but not drafted.

Fourteen of the twenty-two turned out to be the same smell found in two languages, so they collapse into seven language-neutral entries. The other eight stay single-language idioms. The proposal is fifteen entries in all.

### Language-neutral entries

Each of these has its own steps per language in the card, the way `structured-concurrency` already names a construct per language. The `languages` column lists the languages whose guides back the entry; the others can be added when a card has steps for them.

| Proposed smell | Proposed entry | Found as | Languages | What it does |
|---|---|---|---|---|
| `module_state` | `owned-state` | Python `module_mutable_state`, Go `package_state` | python, go, typescript, csharp | Mutable state at module or package level gets an owner the caller constructs and passes in. |
| `costly_accessor` | `accessor-to-method` | Python `costly_property`, C# `heavy_property_getter` | python, csharp | A property or getter that does I/O, blocks, throws or copies becomes a named method, or a cached value when pure. |
| `failure_matched_by_text` | `typed-failures` | Python `exception_inspection`, Go `error_string_match` | python, go, typescript, csharp | Code that tells failures apart by message or error code gets distinct types or sentinels from the producer. |
| `catch_all_handler` | `narrow-catch` | Python `swallowed_catch_all`, C# `catch_all_handler` | python, csharp | A catch-all that logs and carries on below the program's edge narrows to the failures it handles, or moves to an isolation point. |
| `boolean_flag_parameters` | `named-modes` | C# and Python, both `boolean_flag_parameters` | csharp, python | A flag that selects between behaviours becomes an enum or two methods. |
| `positional_knobs` | `options-parameter` | TypeScript `positional_optionals`, Go `long_parameter_list` | typescript, go | Optional knobs without a natural order are passed as one options object or struct. |
| `wide_try` | `focused-try` | TypeScript and Python, both `wide_try` | typescript, python | A try block that wraps far more than can throw is narrowed to the calls its handler is for. |

Two of these were decided by the re-run rather than the first pass. Catch-all handlers came back in both Python and C# once the filter stopped counting rules that are off by default. In Python, ruff's default `BLE001` skips a handler that logs the traceback, so `except Exception: logger.exception(...); return None` deep in a unit passes the defaults. Focused try blocks came back in Python because neither `PLW0717` nor `TRY300` is in ruff's default set. The Python pass found that the TypeScript card cannot simply list Python, because its steps for carrying the result out of the try and for rethrowing are TypeScript-only. One entry with a step per language works.

The parameter group from the first write-up splits in two. Flag arguments and optional knobs react to different things and have different fixes, and keeping them apart keeps each cue countable. The error group also splits in two. Failures matched by their text are fixed in the code that raises them, and catch-all handlers are fixed in the code that catches.

### Single-language idioms

| Language | Smell | Entry | What it does |
|---|---|---|---|
| Python | `manual_cleanup` | `context-manager` | A hand-written try/finally or acquire/release pair becomes a `with` block or a `contextmanager`. |
| Python | `dynamic_class_magic` | `explicit-over-magic` | Custom metaclasses, `__getattr__` forwarding, `__del__` and data-driven `setattr` become plain declarations. |
| TypeScript | `listener_without_teardown` | `owned-listeners` | A listener installed with an inline arrow or `.bind` gets a stable reference and is removed when its owner ends, including in `useEffect`. |
| TypeScript | `constructor_only_state` | `constructor-local-state` | Fields and parameter properties used only during construction become constructor locals. |
| C# | `exception_as_control_flow` | `csharp-try-pattern` | A catch that turns an expected failure into a value becomes a `bool TryX(..., out T)` method. |
| C# | `constructor_does_work` | `csharp-static-factory` | A constructor that does I/O or blocks on a task keeps only capture, and a static `CreateAsync` does the work. |
| Go | `producer_side_interface` | `go-consumer-interface` | The constructor returns the concrete type, and each consumer declares the small interface it uses. |
| Go | `in_band_error`, `library_panic` | `go-error-return` | Failure signalled by a magic value or a panic is returned as a trailing `error` or `ok bool`. |

Two smells pointing at one entry, as in `go-error-return`, needs no change to the catalog's design: `if_ladder` and `lookup_switch` both point at `decision-table` today, and `repeated_guards` and `raw_input_types` both point at `boundary-parsing`.

A Python `except Exception:` that wraps one parse and returns a default matches both `catch_all_handler` and C#'s `exception_as_control_flow`. That is intended: the judge sees both entries and weighs them, and the `narrow-catch` card hands that case to the Try pattern in C#.

## Where the guides disagree with each other or with the catalog

The guides pull in different directions on how an expected failure should be reported. The C# Framework Design Guidelines say not to use exceptions for normal control flow and offer the Try pattern. The Google TypeScript guide prefers throwing over returning an object with an error property. Go's guides want the failure returned as a value and never as a panic. `railway-workflow` proposes a result type in every language. The C# and Go candidates are consistent with their guides, but `railway-workflow` is not consistent with the TypeScript guide, and in Go it argues against the language's own idiom (next section).

## Existing entries that fit some languages badly

These changes touch the live catalog. They were decided on 2026-12-02 to be held with the new entries and to land with the code change after item 6.

**`interleaved_error_checks` and `railway-workflow` in Go.** Three or more `if err != nil { return ... }` checks between steps is the shape Go Code Review Comments and the Google Go guide prescribe, and the Google guide's section on generics argues against building a result-type DSL. The cue would fire on most non-trivial Go functions and steer them towards a pattern the guides advise against. The smell is not offered for Go, which the new `languages` field on smells allows.

**`unstructured_concurrency` and `structured-concurrency` in Go.** The cue lists `.Wait()` as a smell, but in Go `sync.WaitGroup.Wait()` and `errgroup.Group.Wait()` are the fix. The cue misses Go's actual sign, a `go` statement whose goroutine nothing waits for or cancels, and the card names no Go construct. The fix is a cue that names the bare `go` statement, a Go line in step 2 (`errgroup.WithContext`, or a `WaitGroup` with a context passed down), and a step 4 that does not flag `Wait()` in Go.

**`manual_collection_loop` and `collection-pipeline` in Go.** The cue describes idiomatic Go, `var s []T` followed by `append`, and Go has no general pipeline to point to. No guide says to avoid loops, so this is weaker evidence than the railway case. The Go step names the `slices` and `maps` helpers where one exists and otherwise extracts the loop into a named function.

**`ports-and-adapters` in Go.** Step 1 gains a line saying that in Go the port is a small unexported interface in the consumer's package. Without it, applying the card produces the producer-side interface that `go-consumer-interface` exists to undo.

**`railway-workflow` in TypeScript.** A trap notes that the Google TypeScript guide prefers throwing to returning error objects, so a proposal is not judged off-idiom by a reviewer who follows that guide.

**`unstructured_concurrency` in C#.** A `.Result` inside a constructor or a property getter already matches this smell, but `structured-concurrency` says to make the caller asynchronous, which a constructor or a property cannot be. `csharp-static-factory` and `accessor-to-method` are added to the smell's `points_to`, so they compete on C# units. `tracks.candidates` already filters entries by language.

## A mismatch found on the way

`lib/crossroads/ground.py` maps `.js`, `.jsx` and `.mjs` to `javascript`, while `lib/crossroads/facts.py` maps them, and `.cjs`, to `typescript`. Today this only affects the language label on a smell case. Once smells and entries are scoped by language, a JavaScript unit would see none of the TypeScript entries, although `owned-listeners` and `focused-try` apply to JavaScript unchanged. `options-parameter` does not quite: its TypeScript step declares an interface, which in JavaScript would be a JSDoc typedef, so the card needs that alternative named if JavaScript is treated as TypeScript (found while drafting the card on 2026-12-02). The code change in item 10 should either let the catalog treat `javascript` as `typescript` or list both in those entries' `languages`.

## Decisions, 2026-12-02

Four decisions were taken on 2026-12-02, and item 10 in `crossroads-plan.md` records the same.

**The linter filter is read narrowly.** A rule counts as already covered only when the linter flags it at its default or common recommended setting. For Python that is ruff's default rule set, which the re-run took from ruff's Default Rules page (https://docs.astral.sh/ruff/default-rules/, fetched on 2026-12-02) with 407 rules. The first version of this document said ruff turns on only a small default set; that was wrong, and the re-run used the page. For C# it is the analyzers at default or under `AnalysisMode=Recommended`, and for Go the golangci-lint default linters (errcheck, govet, ineffassign, staticcheck and unused) and staticcheck's default checks. The TypeScript pass already used typescript-eslint's strict and stylistic configs and ESLint's recommended set.

**Shared smells become neutral entries.** Module state and accessors that do work were decided as neutral on 2026-12-02. The error-matching and parameter groups were left until after the re-run, and are resolved above as four neutral entries: `typed-failures`, `narrow-catch`, `named-modes` and `options-parameter`. Focused try blocks became neutral when the re-run found them in Python.

**Fixes to existing entries wait with the new entries.** They land together with the code change once item 6 has its note.

**TypeScript lands first, starting with `owned-listeners`.** The first TypeScript batch is `owned-listeners`, then the neutral entries that have TypeScript steps (`owned-state`, `typed-failures`, `options-parameter`, `focused-try`), then `constructor-local-state`.

## Landed, 2026-12-03

The first TypeScript batch landed in the live catalog on 2026-12-03, in the order decided on 2026-12-02: `owned-listeners` with the smell `listener_without_teardown` (weight 3), then the neutral entries with TypeScript steps, `owned-state` with `module_state` (weight 3), `typed-failures` with `failure_matched_by_text` (weight 3), `options-parameter` with `positional_knobs` (weight 2) and `focused-try` with `wide_try` (weight 2), and last `constructor-local-state` with `constructor_only_state` (weight 2). Every one of the six entries has the kind `idiom`. Cues, weights, titles and summaries are the drafts' own, and the cards are the draft cards as written, with the decisions in their merge notes applied: TypeScript stays in `owned-state`, the `typed-failures` cue excludes the single translating adapter, and `options-parameter` fires at three knobs, still provisionally.

Both the six smells and the six entries carry `languages = ["typescript"]` and nothing else, including the four neutral entries whose cards have steps for Python, Go or C#. Those languages land in later batches, and offering the neutral entries to them now would mix two catalogs per language in the decision data. Their steps stay in the live cards, so the cards need no rewrite when the languages are added, and a comment under each neutral card's title says that the card is currently offered for TypeScript only and that the other lines are kept on purpose. JavaScript units are scoped as TypeScript by item 10's code change, which is what lets `owned-listeners` and `focused-try` apply to them unchanged. For `options-parameter`, step 2 of the live card names a JSDoc `@typedef` with optional properties as the JavaScript form of the interface, which settles the mismatch described above.

Four of the fixes to existing entries landed the same day. The `unstructured_concurrency` cue now names a `go` statement whose goroutine nothing waits for or cancels, and limits `.Wait()` to a wait on a task, so that Go's `WaitGroup.Wait()` and `errgroup.Group.Wait()` no longer match it. The `structured-concurrency` card names `errgroup.WithContext`, or a `sync.WaitGroup` with a `context.Context` passed down, in step 2, says in step 4 that Go's `Wait()` is the fix rather than a blocking wait to remove, and its trap about lost errors now covers a bare `go` statement. The `collection-pipeline` card's step 3 tells Go to use a `slices` or `maps` helper where one does the whole job and otherwise to extract the loop into a named function; its first done-when line was loosened for Go to match, since that named function still holds an accumulator. The `ports-and-adapters` card's step 1 says that in Go the port is a small unexported interface in the consumer's package. The `railway-workflow` card has a TypeScript trap: the Google TypeScript guide prefers throwing to returning error objects, so a proposal keeps the result type inside the workflow and says that it departs from that guide.

Two related changes did not land with this batch. The C# change to `unstructured_concurrency`, which adds `csharp-static-factory` and `accessor-to-method` to its `points_to`, waits for the C# batch, because neither entry exists yet. Taking `interleaved_error_checks` and `manual_collection_loop` away from Go is part of the code change through the new `languages` field on smells, not of this batch. If `manual_collection_loop` is not offered for Go, the new Go step in `collection-pipeline` is reachable by no smell for now; it was landed anyway, as decided, so that the card is right for Go if that changes.

## Still open

**Cards for the neutral entries.** Draft cards for all seven neutral entries were written on 2026-12-02 and are in `style-catalog/cards/`: `owned-state.md`, `accessor-to-method.md`, `typed-failures.md`, `narrow-catch.md`, `named-modes.md`, `options-parameter.md` and `focused-try.md`. Each holds a proposed smell with a merged cue and weight, the card as it would go into `catalog/cards/`, and merge notes that say what came from which draft and what was written new. The TypeScript and C# steps no pass had drafted (for `owned-state` and `typed-failures`, and TypeScript for `accessor-to-method`) were written and checked against those languages' guides; they have not yet been tried on real code. Drafting raised questions, and they were decided on 2026-12-02; each card records its decisions in its merge notes, and item 10 in `crossroads-plan.md` records the same.

Every new entry has the kind `idiom`, including the neutral ones. In `lib/crossroads/config.py` the kind is only a required label and nothing branches on it, while `languages` does the scoping, so a neutral entry is simply an idiom with more than one language. TypeScript is dropped from `accessor-to-method`: its only backing was the Google guide's "getters must be pure", a rule the TypeScript pass had itself rejected as rare and local, so the table above and the first TypeScript batch no longer list it there, and it can come back if a run reports a costly getter. TypeScript stays in `owned-state`, where the guide backs only `export let` and static-only classes but the smell is common in real TypeScript and no default linter catches its usual forms. The Python half of `named-modes` stays, with its card stating that it rests on ruff's documentation for off-by-default rules rather than on a guide.

Three cues changed. The `narrow-catch` cue no longer counts a Python bare `except:` or a silent `except Exception:`, which ruff's defaults flag, and keeps the catch-all that logs, which `BLE001` exempts; every C# form stays, since CA1031 is off by default. The `typed-failures` cue excludes a code check inside a single adapter that translates it into a typed failure, because that adapter is the card's own fix, and its step 5 now says a C# `when` filter reads typed properties only, naming the language reference's `ex.Message.Contains("access denied")` example as the case to avoid. `options-parameter` fires at three knobs, which stays provisional until the card has been run on a real Go unit. What remains open in the cards is listed in their merge notes: whether five statements suits Python's `wide_try` cue, TypeScript for `named-modes` and its boundary with `options-parameter`, and the C# guidelines' edition.

**The Go context rule.** A `context.Context` stored in a struct field passes the narrow filter: removing it means threading `ctx` through every method that used it, and no existing entry covers it. It is flagged in `style-catalog/go.md` and not yet drafted.

**The C# guidelines' edition.** The C# candidates rest on the second edition of the Framework Design Guidelines, which is what Microsoft Learn publishes. A third edition exists but is not freely online, and whether it changed any of these rules has not been checked.

**Links.** Every link in the four appendices was fetched on 2026-12-02 and its anchor found. None was wrong. One cited section did not exist: the Go pass cited a Google best-practices section called "Returning interfaces", and that advice sits under "Designing effective interfaces", which the citation now names.
