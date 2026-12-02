# C# idiom candidates for the crossroads catalog (plan item 10, reading pass)

**Re-run on 2026-12-02 under the narrow linter reading.** The first pass, also written on 2026-12-02, rejected a guideline whenever an analyzer rule targets it, even a rule that is off by default and off under `AnalysisMode=Recommended`. On 2026-12-02 the user decided the narrower reading (see "Decisions, 2026-12-02" in `../crossroads-style-catalog.md`): a rule counts as already covered only when the .NET analyzers flag it at their default or under `Recommended`. The re-run decided every row again whose only analyzer was off in both modes. One guideline now survives, catch-all handlers, as candidate 1.5 (`catch_all_handler` → `csharp-narrow-catch`). The others stay rejected, because they fail the shape and judgment filter, because an existing entry covers them, or because they were already folded into candidates 1.2 and 1.4; the table in section 2 now gives that reason in place of the analyzer. The re-run re-checked each rule's state against the SDK's own globalconfig files and the rule pages, and found one wrong fact: CA2027 does not ship in SDK 10.0.200 at all, and its rule page says .NET 11 enables it only as a suggestion. Every link in the file was fetched on 2026-12-02 and its anchor confirmed. None was wrong. The list is in section 4. Open question 1 is answered and marked so.

Read on 2026-12-02. Sources read from the live pages that day:

- .NET C# coding conventions, https://learn.microsoft.com/dotnet/csharp/fundamentals/coding-style/coding-conventions (page updated 2026-03-30).
- Framework Design Guidelines (FDG), https://learn.microsoft.com/dotnet/standard/design-guidelines/ : the pages Exception Throwing, Exceptions and Performance, Using Standard Exception Types, Constructor Design, Property Design, Parameter Design, Member Overloading and Guidelines for Collections. The pages still carry the 2nd-edition (2008) text.
- Best practices for exceptions, https://learn.microsoft.com/dotnet/standard/exceptions/best-practices-for-exceptions (page updated 2026-03-30), read in the re-run for candidate 1.5.
- David Fowler, ASP.NET Core Async Guidance, https://github.com/davidfowl/AspNetCoreDiagnosticScenarios/blob/master/AsyncGuidance.md
- Analyzer filter: https://learn.microsoft.com/dotnet/fundamentals/code-analysis/overview and the quality-rule list, https://learn.microsoft.com/dotnet/fundamentals/code-analysis/quality-rules/ . The first pass checked each rule's default state in `AnalyzerReleases.Shipped.md` on `dotnet/sdk` main, and checked what `AnalysisMode=Recommended` enables in the locally installed SDK 10.0.200 (`analysislevel_10_recommended.globalconfig`). The re-run checked the same rules again in `analysislevel_10_default.globalconfig`, `analysislevel_10_recommended.globalconfig` and `analysislevel_10_all.globalconfig` in that SDK, and against the "Enabled by default" line on each rule's page.

**How the analyzer filter is read.** Many CA rules that target exactly these guidelines exist but are **Disabled** by default and are *not* switched on by `Recommended`. The list includes CA1002, CA1024, CA1031, CA1062, CA1065, CA1810, CA1819, CA1849, CA2000, CA2007, CA2207, CA2214 and CA2227, which only `AnalysisMode=All` turns on. CA1021 and CA1045 are in the SDK but not enabled even by `All`, and CA2027 is not in SDK 10.0.200. The first pass let any of these reject a guideline. Since the decision of 2026-12-02, none of them does: a rule rejects a guideline only when it is on at default or under `Recommended`. The table in section 2 still names the off rules and their state, so a reader can see what a team gets by turning them on.

The language key for every entry below is `csharp`, the value `facts.py` uses and the one `tracks.candidates` would filter on.

---

## 1. Candidates

### 1.1 `exception_as_control_flow` → `csharp-try-pattern`

- **Smell id:** `exception_as_control_flow` (new smell)
- **cue:** `"a try/catch around one call whose catch turns an expected failure (parse, lookup, not found, already exists) into a default value, flag or other branch"`
- **weight:** 3
- **Entry id:** `csharp-try-pattern`, kind `idiom`, languages `["csharp"]`
- **Title:** Try pattern for expected failures
- **Summary:** "An expected failure is reported by throwing and caught one line later; make it part of the signature with a `bool TryX(..., out T)` method or a tester before the doer."
- **Source:** FDG, Exception Throwing ("DO NOT use exceptions for the normal flow of control, if possible"), https://learn.microsoft.com/dotnet/standard/design-guidelines/exception-throwing ; FDG, Exceptions and Performance, the sections "Tester-Doer Pattern" and "Try-Parse Pattern" ("DO use the prefix 'Try' and Boolean return type", "DO provide an exception-throwing member for each member using the Try-Parse Pattern"), https://learn.microsoft.com/dotnet/standard/design-guidelines/exceptions-and-performance
- **Filter:** (1) No CA or IDE rule flags a catch that converts a specific exception into a value. CA1031 only covers catching the *general* `Exception` (and is disabled by default), and CA1854 only covers `ContainsKey` followed by the indexer, not `catch (KeyNotFoundException)`. (2) It changes the signature of the callee or adds a tester member, and it takes judgment to decide which failures are "expected" and whether the operation has a race (FDG exempts those). (3) The nearest entry is `railway-workflow`. Its cue needs 3 or more interleaved exits, while this smell is one operation. Its card already says "No step throws for an expected failure", but it answers with a result type over a sequence. In C# the idiomatic answer for a single operation is the Try method, which the BCL itself uses (`int.TryParse`, `Dictionary.TryGetValue`).
- **Draft card** (`catalog/cards/csharp-try-pattern.md`):

```markdown
# Try pattern for expected failures

**Fits when** a call throws for a failure the caller expects and handles, and a `catch` right around it turns the exception into a default, a flag or another branch.

**Steps**
1. Name the expected failure in one phrase (not a number, no such key, already taken). Only that failure moves into the signature. Everything else keeps throwing.
2. If the BCL already has a Try form (`TryParse`, `TryGetValue`, `TryAdd`, `TryDequeue`), call it and delete the `try`/`catch`.
3. Otherwise add `bool TryX(<inputs>, [NotNullWhen(true)] out T? result)` next to the throwing `X`, and make `X` call `TryX` and throw when it returns false. Put the logic in `TryX`, not in a `catch` inside it.
4. When the check is cheap and nothing else can change the state between check and call, a tester property or method (`CanX`, `IsReadOnly`, `Exists`) in front of the doer is enough. Use it instead of the Try method.
5. Change the caller to branch on the returned `bool`.

**Traps**
- Do not let `TryX` swallow other failures. It returns false only for the named one, and I/O errors, bugs and cancellation still throw.
- Do not use tester-doer across threads or processes (files, shared caches, the database). The state can change between test and call, so use the Try method or keep the exception.
- Do not drop the throwing `X` when other callers rely on it. FDG pairs every Try method with a throwing member.
- In an `async` method an `out` parameter is not allowed. Return `T?` or a small result record instead, and say so in the proposal.

**Done when**
- No `catch` in the unit exists only to turn an expected failure into a value.
- The expected failure is visible in a signature as a `bool` return, and every other failure still throws.
```

### 1.2 `constructor_does_work` → `csharp-static-factory`

- **Smell id:** `constructor_does_work` (new smell)
- **cue:** `"a constructor that does I/O, blocks on or starts a Task, calls a virtual member, or runs logic beyond checking and storing its parameters"`
- **weight:** 3
- **Entry id:** `csharp-static-factory`, kind `idiom`, languages `["csharp"]`
- **Title:** Thin constructor, static factory
- **Summary:** "The constructor loads, computes or waits; keep it to storing what it is given and move the work into a static (async) factory that returns a ready instance."
- **Source:** FDG, Constructor Design ("DO minimal work in the constructor", "CONSIDER using a static factory method instead of a constructor if the semantics of the desired operation do not map directly to the construction of a new instance", "AVOID calling virtual members on an object inside its constructor"), https://learn.microsoft.com/dotnet/standard/design-guidelines/constructor ; Async Guidance, Scenarios › "Constructors" (do not block on async work in a constructor; use a static `CreateAsync` factory), https://github.com/davidfowl/AspNetCoreDiagnosticScenarios/blob/master/AsyncGuidance.md#constructors
- **Filter:** (1) No rule flags I/O or computation in a constructor. CA2214 (virtual call in a constructor) covers only one sub-case and is disabled by default. Blocking on a task is flagged only when CA1849 is enabled, and it is disabled by default and not in Recommended. (2) It changes the class's construction surface (private constructor, static factory, callers and DI registration), and it takes judgment to decide what is work and what is capture. (3) `structured-concurrency` step 4 says "make the caller asynchronous", but a constructor cannot be async, and that card does not name the factory move. The non-async cases (file reads, HTTP, heavy parsing in a constructor) are covered by no entry. `functional-core-shell` is about branching mixed with I/O, not about construction. **Partly an existing smell:** a `.Result` or `.Wait()` inside a constructor already matches `unstructured_concurrency`, so this entry should probably also be added to that smell's `points_to`, so that C# runs see both (see the open questions).
- **Draft card** (`catalog/cards/csharp-static-factory.md`):

```markdown
# Thin constructor, static factory

**Fits when** a constructor reads files, calls a service, waits on a task, calls a virtual member, or computes state, instead of only checking and storing its arguments.

**Steps**
1. Split the constructor body into capture (store arguments, guard them) and work (everything else). Only capture stays in the constructor.
2. Make the constructor take the results of the work as parameters, and make it `private` (or `internal`) once a factory exists.
3. Add `public static async Task<T> CreateAsync(<original inputs>, CancellationToken ct)` (or a synchronous `Create` when nothing is awaited) that does the work, awaits instead of blocking, and calls the constructor.
4. Move calls to virtual members out of the constructor and into the factory, or into an explicit `InitializeAsync` that the factory awaits.
5. Change the callers. Under dependency injection, register the factory (`services.AddSingleton(sp => ...)`) or move the work into a hosted service that runs before first use.

**Traps**
- Do not leave a half-built object reachable. Callers get an instance only from the factory, after the work succeeded.
- Do not replace blocking with fire-and-forget (`_ = LoadAsync()` in the constructor). That is the `structured-concurrency` smell in a new place.
- Guards on arguments stay in the constructor. This card moves work, not validation.
- If the type is resolved from a container that cannot call a factory, say so in the proposal rather than adding a service locator.

**Done when**
- The constructor only stores and checks its arguments, and contains no `await`, `.Result`, `.Wait()`, I/O or virtual call.
- Every instance is created through the factory or with ready values, and each piece of work runs in one place.
```

### 1.3 `boolean_flag_parameters` → `csharp-enum-over-bools`

- **Smell id:** `boolean_flag_parameters` (new smell). The smell itself is language-neutral (Fowler's "flag argument"). It is in this list because the FDG states it as a rule with a C#-specific answer.
- **cue:** `"a method with 2 or more bool parameters, or one bool parameter that selects between two different behaviours in the body"`
- **weight:** 2
- **Entry id:** `csharp-enum-over-bools`, kind `idiom`, languages `["csharp"]`
- **Title:** Enum or separate methods instead of flag booleans
- **Summary:** "Booleans steer what the method does; replace them with a named enum (or `[Flags]` enum), or split the method where a flag picks a different operation."
- **Source:** FDG, Parameter Design, section "Choosing Between Enum and Boolean Parameters" ("DO use enums if a member would otherwise have two or more Boolean parameters", "DO NOT use Booleans unless you are absolutely sure there will never be a need for more than two values", "CONSIDER using Booleans for constructor parameters that are truly two-state values and are simply used to initialize Boolean properties"), https://learn.microsoft.com/dotnet/standard/design-guidelines/parameter-design#choosing-between-enum-and-boolean-parameters
- **Filter:** (1) No CA or IDE rule counts bool parameters. (2) It changes the signature and often splits the method, and it takes judgment to decide between an enum (one operation with modes), a `[Flags]` enum (independent options) and separate methods (different operations). (3) No entry covers it. `decision-table` is about outcomes computed from inputs, not about what callers pass in.
- **Draft card** (`catalog/cards/csharp-enum-over-bools.md`):

```markdown
# Enum or separate methods instead of flag booleans

**Fits when** a method takes two or more `bool` parameters, or one `bool` that makes the body do a different thing, and call sites read as `Do(x, true, false)`.

**Steps**
1. For each `bool`, write down what `true` and `false` do in the body. Sort them: a flag that picks a different operation, a flag that picks one of several modes of the same operation, and a flag that is an independent option.
2. A flag that picks a different operation becomes two methods with names that say which. Shared steps move to a private helper.
3. Flags that pick a mode become one enum with a member per mode. Name the members after the behaviour, not `True`/`False`. Combinations that were impossible as booleans have no member.
4. Flags that are independent options become a `[Flags]` enum with a `None = 0` member, or a small options record when there are values besides on and off.
5. Change the call sites. Keep the old overload as an `[Obsolete]` forwarder only if the method is public API.

**Traps**
- A constructor `bool` that only sets a `bool` property is fine. FDG allows it, so leave it.
- Validate the enum argument in a public method. The CLR accepts any integer cast to the enum (FDG says not to use `Enum.IsDefined` for that check).
- Do not turn two booleans into four enum members when only three combinations are valid. Model the valid ones.
- Named arguments (`Do(x, recursive: true)`) make call sites readable but leave the shape as it is. They are not the fix when the flag changes the operation.

**Done when**
- No call site passes a bare `true` or `false` to choose behaviour.
- Each method does one operation, and its modes or options are named values.
```

### 1.4 `heavy_property_getter` → `csharp-method-over-property`

- **Smell id:** `heavy_property_getter` (new smell)
- **cue:** `"a property getter that does I/O, blocks on a task, throws, has a side effect, or builds a new collection or array on each read"`
- **weight:** 2
- **Entry id:** `csharp-method-over-property`, kind `idiom`, languages `["csharp"]`
- **Title:** Method, not property, for work
- **Summary:** "A getter does work a caller cannot see from the call site; make it a named method (async when it awaits) and keep properties as cheap, side-effect-free reads."
- **Source:** FDG, Property Design ("properties ... should be seen as smart fields", "AVOID throwing exceptions from property getters ... If a getter can throw an exception, it should probably be redesigned to be a method"), https://learn.microsoft.com/dotnet/standard/design-guidelines/property ; FDG, Guidelines for Collections, "Snapshots Versus Live Collections" ("DO NOT return snapshot collections from properties ... Property getters should be very lightweight operations") and "DO NOT use arrays for properties if the property would have to return a new array ... every time the property getter is called", https://learn.microsoft.com/dotnet/standard/design-guidelines/guidelines-for-collections
- **Filter:** (1) The rules here cover only fragments, and all are disabled by default: CA1065 (throw in a getter), CA1819 (array-returning property) and CA1849 (blocking call). Nothing flags I/O, a database query or a LINQ `ToList()` inside a getter. CA1024 pushes the other way (method to property). (2) It changes the type's surface (property to `GetX()` or `LoadXAsync()`, sometimes a cached field), and it takes judgment to decide what is "cheap" and whether to cache or compute. (3) No entry covers it. A `.Result` in a getter is also `unstructured_concurrency`, but `structured-concurrency` cannot "make the caller asynchronous" for a property, so this entry is the C#-specific way out there too.
- **Draft card** (`catalog/cards/csharp-method-over-property.md`):

```markdown
# Method, not property, for work

**Fits when** reading a property does I/O, waits on a task, throws for a precondition, changes state, or builds a new collection or array each time it is read.

**Steps**
1. For each heavy getter, name what it does in a verb phrase. That phrase is the method name (`LoadOrders`, `GetSnapshot`, `CalculateTotal`).
2. Replace the property with that method. If the work awaits, make it `async Task<T> XAsync(CancellationToken ct)` and remove the `.Result` or `.Wait()`.
3. If callers read the value often and it changes rarely, compute it once (in the factory, on the change that invalidates it, or with `Lazy<T>`) and keep a cheap property over the stored value. Choose either the cache or the method, not both.
4. A collection property that copies on read either returns a read-only view of the live collection (`ReadOnlyCollection<T>`, `IReadOnlyList<T>`), or becomes a method that returns a snapshot.
5. Change the callers. Hoist calls out of loops that used to read the property repeatedly.

**Traps**
- Indexers may throw for a bad argument. FDG exempts them, so leave them.
- Do not add a cache to keep the property shape when the value depends on outside state that can change. A method that is honest about the cost is better.
- Serializers and data binding read properties. Check whether the property is part of a DTO or view model before removing it, and if it is, keep it as a stored value set by the code that loads it.

**Done when**
- Every property getter in the type is a cheap read with no I/O, no waiting, no side effect and no throw.
- Work and snapshots are reached through methods whose names say what they do.
```

### 1.5 `catch_all_handler` → `csharp-narrow-catch` (added in the re-run, 2026-12-02)

- **Smell id:** `catch_all_handler` (new smell)
- **cue:** `"a catch (Exception), catch (SystemException) or bare catch below the program's entry point that logs, returns a default or carries on instead of rethrowing"`
- **weight:** 3
- **Entry id:** `csharp-narrow-catch`, kind `idiom`, languages `["csharp"]`
- **Title:** Catch what you handle, where you can handle it
- **Summary:** "A catch-all deep in the code treats bugs like the one failure the author expected; catch the specific types (with a filter where needed) or move the catch-all to the one top-level handler."
- **Source:** FDG, Using Standard Exception Types, section "Exception and SystemException" ("DO NOT catch System.Exception or System.SystemException in framework code, unless you intend to rethrow", "AVOID catching System.Exception or System.SystemException, except in top-level exception handlers"), https://learn.microsoft.com/dotnet/standard/design-guidelines/using-standard-exception-types#exception-and-systemexception ; .NET C# coding conventions, "Language guidelines" ("Only catch exceptions that can be properly handled; avoid catching general exceptions. For example, sample code shouldn't catch the System.Exception type without an exception filter"), https://learn.microsoft.com/dotnet/csharp/fundamentals/coding-style/coding-conventions#language-guidelines ; Best practices for exceptions, "Use try/catch/finally blocks to recover from errors or release resources" ("When your code can't recover from an exception, don't catch that exception. Enable methods further up the call stack to recover if possible"), https://learn.microsoft.com/dotnet/standard/exceptions/best-practices-for-exceptions#use-trycatchfinally-blocks-to-recover-from-errors-or-release-resources
- **Filter:** (1) CA1031 ("Do not catch general exception types", https://learn.microsoft.com/dotnet/fundamentals/code-analysis/quality-rules/ca1031) targets this directly, but its page says "Enabled by default in .NET 10: No", and SDK 10.0.200 turns it on only under `AnalysisMode=All`, not under `Recommended`. No IDE rule or compiler warning flags it. Under the decided reading nothing a team normally runs flags it. CA2200 (rethrow with `throw ex`) is on by default but is about how to rethrow, not about what to catch. (2) The fix changes the shape of the method and often of its caller: the catch-all is replaced by typed catches, deleted so the exception reaches the caller, or moved to a request, message or loop boundary in another class. It takes judgment to decide which failures the method can actually handle and where the top level of this program is. (3) No entry covers it. `railway-workflow` turns expected failures into values and says "let unexpected errors throw", but its cue needs three or more interleaved exits and it does not tell a reader where an unexpected error should be caught. `structured-concurrency` covers a fire-and-forget task whose failure nobody sees, not a catch that swallows a failure in plain sight.
- **Overlap with `csharp-try-pattern` (1.1).** A `catch (Exception)` around one `int.Parse` that returns a default matches both cues: it is a catch-to-value for an expected failure, and it is a catch-all. The two cards meet in step 3 below: when the catch-all exists only to turn one named, expected failure into a value, this card hands over to the Try pattern. The two smells point at different entries, so a unit that matches both offers the catalog track both, and the judge weighs them. That is the intended outcome, not a duplicate. A catch-all that guards several calls, or one where the author did not name the failure, belongs here only.
- **Overlap with Python's `exception_inspection` (`style-catalog/python.md`, candidate 2).** None in the smell. `exception_inspection` reacts to a catcher that tells failures apart by message or code and fixes the *raising* side with distinct types. This smell reacts to a catcher that does not tell failures apart at all and fixes the *catching* side. The C# counterpart of `exception_inspection` is `catch (Exception ex) when (ex.Message.Contains(...))`, which belongs to the shared group "Failures told apart by their text" in `../crossroads-style-catalog.md`, and this card's traps forbid it as a way to narrow a catch. The Python pass rejected the catch-all rule itself because of ruff `E722` (bare `except`, which is in ruff's default set) and `BLE001` (blind `except Exception`, which is not). Under the narrow reading, `except Exception:` is in the same position as CA1031 here, so the Python re-run should look at it; if it survives there too, this becomes a fifth shared group and a candidate for one neutral entry with per-language steps.
- **Draft card** (`catalog/cards/csharp-narrow-catch.md`):

```markdown
# Catch what you handle, where you can handle it

**Fits when** a method below the program's entry point catches `Exception` or `SystemException`, or has a bare `catch`, and then logs, returns a default, sets a flag or carries on, so a bug or an outage is handled the same way as the one failure the author had in mind.

**Steps**
1. For each catch-all, list what the `try` body can throw that this method can do something useful about (a timeout, a missing file, a conflict, a value that does not parse), and what it does for each.
2. If the list is empty, delete the catch and let the exception reach the caller. Clean-up that sat in the catch moves to `using` or `finally`.
3. If the catch exists only to turn one named, expected failure into a value, apply the Try pattern (`csharp-try-pattern`) instead, and stop here.
4. Otherwise replace the catch-all with one `catch` per listed type, most derived first. Where a type is too broad, add a `when` filter on a typed property (`HttpRequestException.StatusCode`, `SqlException.Number`, `IOException` subtypes), never on the message.
5. If the catch-all exists so that one failure does not stop the rest (one request, one message, one iteration of a worker loop), move it to the single place that owns that boundary: the middleware, the hosted service's loop, the message handler's outer loop, or `Main`. Log there once, with the exception, and fail that unit of work.
6. Where a method must add context, wrap and rethrow (`throw new XException("...", ex)`) or rethrow with `throw;`. Do not log and rethrow at every level.

**Traps**
- `catch (Exception ex) when (ex is not OperationCanceledException)` deep in the code is still a catch-all. That filter is right only at the top-level handler.
- Do not swallow `OperationCanceledException`. Cancellation has to reach the caller that asked for it.
- Do not filter on `ex.Message`. Messages are localized and change between versions.
- Keep a catch-all where nothing above it would catch: a thread you start yourself, a callback from native or third-party code, a finalizer. Say in the proposal that this is the top level for that code.
- A fire-and-forget task whose failure nobody observes is `structured-concurrency`'s smell, not this one. Fix that first.

**Done when**
- No catch of `Exception` or `SystemException` and no bare `catch` remains below the top-level handlers, except ones that end in `throw;`.
- Each remaining `catch` names a type the method handles, and its body does something specific to that type.
- An unexpected failure reaches a top-level handler with its stack trace intact.
```

### Proposed TOML (for the reviewer to paste once item 6 allows it)

```toml
[smells.exception_as_control_flow]
cue = "a try/catch around one call whose catch turns an expected failure (parse, lookup, not found, already exists) into a default value, flag or other branch"
points_to = ["csharp-try-pattern"]
weight = 3
languages = ["csharp"]

[smells.constructor_does_work]
cue = "a constructor that does I/O, blocks on or starts a Task, calls a virtual member, or runs logic beyond checking and storing its parameters"
points_to = ["csharp-static-factory"]
weight = 3
languages = ["csharp"]

[smells.boolean_flag_parameters]
cue = "a method with 2 or more bool parameters, or one bool parameter that selects between two different behaviours in the body"
points_to = ["csharp-enum-over-bools"]
weight = 2
languages = ["csharp"]

[smells.heavy_property_getter]
cue = "a property getter that does I/O, blocks on a task, throws, has a side effect, or builds a new collection or array on each read"
points_to = ["csharp-method-over-property"]
weight = 2
languages = ["csharp"]

[smells.catch_all_handler]
cue = "a catch (Exception), catch (SystemException) or bare catch below the program's entry point that logs, returns a default or carries on instead of rethrowing"
points_to = ["csharp-narrow-catch"]
weight = 3
languages = ["csharp"]

[entries.csharp-try-pattern]
kind = "idiom"
languages = ["csharp"]
title = "Try pattern for expected failures"
summary = "An expected failure is reported by throwing and caught one line later; make it part of the signature with a bool TryX(..., out T) method or a tester before the doer."

[entries.csharp-static-factory]
kind = "idiom"
languages = ["csharp"]
title = "Thin constructor, static factory"
summary = "The constructor loads, computes or waits; keep it to storing what it is given and move the work into a static (async) factory that returns a ready instance."

[entries.csharp-enum-over-bools]
kind = "idiom"
languages = ["csharp"]
title = "Enum or separate methods instead of flag booleans"
summary = "Booleans steer what the method does; replace them with a named enum (or [Flags] enum), or split the method where a flag picks a different operation."

[entries.csharp-method-over-property]
kind = "idiom"
languages = ["csharp"]
title = "Method, not property, for work"
summary = "A getter does work a caller cannot see from the call site; make it a named method (async when it awaits) and keep properties as cheap, side-effect-free reads."

[entries.csharp-narrow-catch]
kind = "idiom"
languages = ["csharp"]
title = "Catch what you handle, where you can handle it"
summary = "A catch-all deep in the code treats bugs like the one failure the author expected; catch the specific types (with a filter where needed) or move the catch-all to the one top-level handler."
```

The `languages` field on smells does not exist yet. The plan's step 3 adds it.

---

## 2. Rejected, with reason

Analyzer states: "Rec. warning" means `AnalysisMode=Recommended` raises the rule to a warning (SDK 10.0.200). "Default warning" means it is on with no configuration. "Disabled" means it is off in both Default and Recommended. Since the re-run of 2026-12-02 a Disabled rule never rejects a guideline on its own. Rows whose first-pass reason was a Disabled rule are marked **Re-run** and say why the guideline still fails, or that it now survives.

| Rule | Source section | Killed by |
|---|---|---|
| Avoid `async void`; return `Task` | Async Guidance, "Async void"; "Implicit async void delegates" | `structured-concurrency` (cue names `async void`) |
| Avoid `.Result` / `.Wait()`; async all the way | Async Guidance, "Asynchrony is viral", "Avoid using Task.Result and Task.Wait" | `structured-concurrency` (cue names `.Wait()`; step 4 makes the caller asynchronous). **Re-run:** CA1849 is Disabled, so it no longer counts, but the existing entry still covers the rule |
| Don't use `Task.Run` for long-running blocking work | Async Guidance, "Avoid using Task.Run for long-running work" | `structured-concurrency` (trap: "a job, not a task") |
| Timer callbacks: no async void, use `PeriodicTimer` loop | Async Guidance, Scenarios › "Timer callbacks" | `structured-concurrency` |
| `ConcurrentDictionary.GetOrAdd` blocking in factory; cache `Task`/`AsyncLazy` | Async Guidance, Scenarios › "ConcurrentDictionary.GetOrAdd" | `structured-concurrency` (the `.Result` cue); the rest is a local fix, not a shape change |
| Flow `CancellationToken` to every API | Async Guidance, "Always flow CancellationToken(s)" | CA2016 (Rec. warning) |
| `CancellationToken` parameter last | (FDG parameter order, analyzer) | CA1068 (Rec. warning) |
| Dispose timeout `CancellationTokenSource`; cancel `Task.Delay` after `WhenAny` | Async Guidance, "Always dispose CancellationTokenSource(s)", "Cancelling uncancellable operations" | **Re-run:** CA2000 is Disabled, and CA2027 is not in SDK 10.0.200 (its page says .NET 11 enables it as a suggestion only), so neither counts. Still rejected because the fix is mechanical: a `using` on the source and a cancel of the delay, with no change to the method's shape |
| `TaskCompletionSource` with `RunContinuationsAsynchronously` | Async Guidance, same-named section | CA2247 covers the enum mix-up (Default warning); the option itself is a one-argument fix, not a shape change |
| `FlushAsync` before dispose / `await using` | Async Guidance, "Always call FlushAsync ..." | Mechanical, no shape change |
| Prefer `async`/`await` over returning `Task` directly | Async Guidance, same-named section | Mechanical (add `async`/`await`), no judgment about shape |
| Prefer `await` over `ContinueWith` | Async Guidance, "Prefer await over ContinueWith" | Mostly `structured-concurrency` (lost errors, `.Result` in the continuation); otherwise a mechanical rewrite. See open questions |
| `Task.FromResult` over `Task.Run` for trivial values | Async Guidance, "Prefer Task.FromResult over Task.Run" | Mechanical one-line change |
| AsyncLocal usage | Async Guidance, "AsyncLocal<T>" | Niche infrastructure concern, not a unit smell |
| Catch only what you can handle; no `catch (Exception)` without a filter | Coding conventions, Language guidelines; FDG Using Standard Exception Types ("AVOID catching System.Exception ... except in top-level exception handlers") | **Re-run: survives as candidate 1.5** (`catch_all_handler` → `csharp-narrow-catch`). CA1031 is Disabled in Default and Recommended |
| Rethrow with `throw;` | Coding conventions, try-catch section | CA2200 (Default warning) |
| Don't throw `Exception`, `SystemException`, reserved types | FDG Using Standard Exception Types | CA2201 (Rec. warning) |
| Throw helpers / exception builder methods | FDG Exception Throwing, "CONSIDER using exception builder methods" | CA1510–CA1513 (Rec. warning) |
| Don't throw in exception filters / finally | FDG Exception Throwing | CA2219 (Rec. warning); rare |
| Don't return error codes; report failures by throwing | FDG Exception Throwing | Conflicts with `railway-workflow`, which the catalog already prefers for expected failures in sequences. Not adding a contradicting entry |
| Don't throw from property getters | FDG Property Design | **Re-run:** CA1065 is Disabled, so it no longer counts. It stays folded into candidate 1.4, which already covers a throwing getter in its cue and steps; a separate entry would duplicate it |
| Validate arguments of public members | FDG Parameter Design, "Validating Arguments" | **Re-run:** CA1062 is Disabled, so it no longer counts. Still rejected: adding a guard is mechanical (and CA1510–CA1513, Rec. warning, already push it to `ArgumentNullException.ThrowIfNull` and its siblings), and where guards pile up, `boundary-parsing` (`repeated_guards`) covers the shape change |
| Avoid `out`/`ref` parameters; don't pass reference types by `ref` | FDG Parameter Design, "Parameter Passing" | **Re-run:** CA1021 and CA1045 are Disabled (not even on under `All`), so they no longer count. Still rejected on the shape and judgment filter: replacing several `out` values with a returned tuple or record changes a signature but takes little judgment, and the one case that needs judgment, an expected failure reported through `bool` plus `out`, is the Try pattern of candidate 1.1, which keeps the `out` on purpose. `ref` on a reference type is rare in application code |
| Use least-derived parameter type | FDG Parameter Design; Guidelines for Collections, "Collection Parameters" | A signature tweak, not a shape change; CA1859 (Rec. warning) pulls the other way for non-public code |
| `params` array design | FDG Parameter Design | API-surface detail, no unit-level shape change |
| Overloads vs default arguments; only longest overload virtual | FDG Member Overloading | Library API design, not a smell in one unit |
| Avoid virtual calls in constructors | FDG Constructor Design | **Re-run:** CA2214 is Disabled, so it no longer counts. It stays folded into candidate 1.2, whose cue and step 4 name the virtual call |
| No exceptions from static constructors; initialize statics inline | FDG Constructor Design, "Type Constructor Guidelines" | **Re-run:** CA1810 and CA2207 are Disabled, so they no longer count. Still rejected: rare in application code, and moving a static constructor's work into inline initializers is mechanical. A static constructor that builds a client or cache is the C# form of the shared-module-state group in `../crossroads-style-catalog.md`, which becomes a neutral entry; its C# steps belong there |
| `required` properties instead of constructors | Coding conventions, "Constructors and initialization" | Compiler CS8618 (nullable on) offers "add `required`"; for types with rules, `ddd-aggregate` (constructor/factory returning only valid instances) |
| No settable collection properties | FDG Guidelines for Collections | **Re-run:** CA2227 is Disabled, so it no longer counts. Still covered by `ddd-aggregate` (`anemic_model`; close the setters) where the type has rules, and on a plain DTO a settable collection is not a smell worth a proposal |
| Don't expose `List<T>` / `Dictionary` in public APIs | FDG Guidelines for Collections | **Re-run:** CA1002 is Disabled, so it no longer counts. Still rejected: changing `List<T>` to `Collection<T>` or `IReadOnlyList<T>` in a public signature is a type swap with no change to the method's shape |
| Return empty, never null, collections | FDG Guidelines for Collections | Nullable reference types flag the null return (CS8603); one-line change |
| Properties should not return arrays | FDG Guidelines for Collections | **Re-run:** CA1819 is Disabled, so it no longer counts. It stays folded into candidate 1.4, whose cue names a getter that builds a new array |
| Use LINQ for collection manipulation | Coding conventions, Language guidelines; "LINQ queries" | `collection-pipeline` |
| `StringBuilder` for appending in loops | Coding conventions, "String data" | Local perf fix; `collection-pipeline` (`string.Join`) where it is a pipeline |
| `using` declaration instead of try/finally Dispose | Coding conventions, try-catch and using | IDE0063 (simple using); mechanical |
| `&&`/`\|\|` over `&`/`\|` | Coding conventions | Not a shape change |
| `Func<>`/`Action<>` over custom delegate types; lambdas for handlers | Coding conventions, "Delegates", "Event handling" | Mechanical, no shape change |
| Object initializers, `new()`, collection expressions | Coding conventions, "new operator", "Arrays and collections" | IDE0017, IDE0090, IDE0300–IDE0305 |
| `var` rules, keyword types | Coding conventions | IDE0007/IDE0008, IDE0049; formatting |
| Static members via class name | Coding conventions, "Static members" | IDE0002 (simplify member access); naming |
| File-scoped namespaces; usings outside namespace | Coding conventions | IDE0161, IDE0065; file layout |
| Indentation, braces, line length, comments | Coding conventions, "Style guidelines" | Formatting (`dotnet format`, IDE0055) |
| Switch over values / modes | (pattern matching, IDE0066) | `decision-table` (lookup_switch); `state-machine` (state_dispatch) |

---

## 3. Open questions for the reviewer

1. **The analyzer reading.** *Answered on 2026-12-02.* The user chose the narrow reading: a rule counts as covered only when the analyzers flag it at default or under `Recommended`. The re-run of the same day applied it, which added catch-all handlers as candidate 1.5 and left every other re-decided rule rejected for the reason now given in section 2.
2. **Shared smells, C#-only entries.** `constructor_does_work` and `heavy_property_getter` partly overlap `unstructured_concurrency` (a `.Result` in a constructor or getter). Should `csharp-static-factory` and `csharp-method-over-property` also be added to `unstructured_concurrency.points_to`? Then, on a C# unit, they would compete with `structured-concurrency`, whose step 4 ("make the caller asynchronous") cannot be done literally for a constructor or a property. This needs the `languages` filter to work per entry, which it already does in `tracks.candidates`.
3. **Is `boolean_flag_parameters` an idiom or a strategy?** The flag-argument smell and its fix are language-neutral. Only the enum and `[Flags]` detail is C#. It may belong as a neutral `strategy` entry with per-language notes in the card, like `railway-workflow` step 3, rather than a C#-only idiom. The same question will likely come up for the other three languages.
4. **Try pattern vs railway.** `railway-workflow` and `csharp-try-pattern` give different answers to "a step fails in an expected way": a result type versus a `bool TryX(out T)`. They are split by count (one operation vs 3 or more interleaved exits), but a unit with two catch-to-value sites sits in between. Is the count enough, or should the cue say "exactly one"?
5. **`ContinueWith` → `await`** was dropped as mostly covered by `structured-concurrency` and otherwise mechanical. If legacy .NET Framework code is in scope for live runs, it may deserve a C#-only entry. Relai-board is TypeScript, so I assumed it is not.
6. **FDG age.** The FDG pages on Learn are the 2008 second edition, and the pages say so. The pages point to a fully revised third edition, which is not freely online, so I did not read it. Candidates 1.1 to 1.4 rest on the second-edition text as published on Learn. Whether the third edition changed any of these four guidelines has not been checked.

---

## 4. Links checked

Every link in this file was fetched on 2026-12-02. Each returned HTTP 200, and each `#anchor` was matched against the heading ids in the fetched page (for the GitHub link, against GitHub's `user-content-` heading ids). No link was wrong, so none was changed. The links added in the re-run are marked "new".

| Link | Page | Anchor |
|---|---|---|
| https://learn.microsoft.com/dotnet/csharp/fundamentals/coding-style/coding-conventions | Checked | — |
| https://learn.microsoft.com/dotnet/csharp/fundamentals/coding-style/coding-conventions#language-guidelines (new) | Checked | Checked |
| https://learn.microsoft.com/dotnet/standard/design-guidelines/ | Checked | — |
| https://learn.microsoft.com/dotnet/standard/design-guidelines/exception-throwing | Checked | — |
| https://learn.microsoft.com/dotnet/standard/design-guidelines/exceptions-and-performance | Checked; holds the sections "Tester-Doer Pattern" and "Try-Parse Pattern" cited in 1.1 | — |
| https://learn.microsoft.com/dotnet/standard/design-guidelines/constructor | Checked | — |
| https://learn.microsoft.com/dotnet/standard/design-guidelines/parameter-design#choosing-between-enum-and-boolean-parameters | Checked | Checked |
| https://learn.microsoft.com/dotnet/standard/design-guidelines/property | Checked | — |
| https://learn.microsoft.com/dotnet/standard/design-guidelines/guidelines-for-collections | Checked; holds "Snapshots Versus Live Collections" cited in 1.4 | — |
| https://learn.microsoft.com/dotnet/standard/design-guidelines/using-standard-exception-types#exception-and-systemexception (new) | Checked | Checked |
| https://learn.microsoft.com/dotnet/standard/exceptions/best-practices-for-exceptions (new) | Checked | — |
| https://learn.microsoft.com/dotnet/standard/exceptions/best-practices-for-exceptions#use-trycatchfinally-blocks-to-recover-from-errors-or-release-resources (new) | Checked | Checked |
| https://learn.microsoft.com/dotnet/fundamentals/code-analysis/overview | Checked | — |
| https://learn.microsoft.com/dotnet/fundamentals/code-analysis/quality-rules/ (new) | Checked | — |
| https://learn.microsoft.com/dotnet/fundamentals/code-analysis/quality-rules/ca1031 (new) | Checked; says "Enabled by default in .NET 10: No" | — |
| https://github.com/davidfowl/AspNetCoreDiagnosticScenarios/blob/master/AsyncGuidance.md | Checked | — |
| https://github.com/davidfowl/AspNetCoreDiagnosticScenarios/blob/master/AsyncGuidance.md#constructors | Checked | Checked |

The Microsoft Learn links redirect to the `en-us` locale, which is expected. The section names quoted without a link in section 2 that name a heading on the Async Guidance, the coding conventions, Parameter Design, Constructor Design or Guidelines for Collections (for example "Async void", "Constructors and initialization", "Parameter Passing", "Type Constructor Guidelines" and "Collection Parameters") were also matched against the heading ids of those pages, and all exist. The Member Overloading page is cited by name only and was not fetched in the re-run.
