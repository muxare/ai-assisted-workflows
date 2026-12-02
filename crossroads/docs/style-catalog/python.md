# Crossroads idiom candidates: Python

Reading pass for plan item 10 (`crossroads/docs/crossroads-plan.md`), done on 2026-12-02. The sources were read from the live pages that day: PEP 8 (https://peps.python.org/pep-0008/), the Google Python Style Guide (https://google.github.io/styleguide/pyguide.html) and the ruff rule index (https://docs.astral.sh/ruff/rules/). Every ruff code named below was confirmed on the rule index, not recalled. The Google anchors are the heading ids the fetched page reported. The page also carries older `s2.5-...` style ids, so check each link once before it goes into a card. (All were checked on 2026-12-02; see the link check near the end.)

**Re-run, 2026-12-02.** The first pass rejected a rule whenever any ruff rule existed for it. The decision recorded in `crossroads-style-catalog.md` ("Decisions, 2026-12-02") reads the linter filter narrowly: a rule counts as covered only when ruff flags it in its default rule set. The re-run took that set from ruff's Default Rules page (https://docs.astral.sh/ruff/default-rules/, fetched 2026-12-02), which lists 407 rules. It includes `E722`, `BLE001`, `B006`, `B008`, `B012`, `SIM115`, `SIM118`, `RUF008`, `RUF009`, `RUF012`, `PLW0602` and `UP024`, but it does not include `E711`, `E712`, `E721` or `E731`. Every row of the rejected table was decided again against that list. Three rules now survive and are added as candidates 6 to 8: focused try blocks, boolean flag parameters, and catch-all handlers that log and suppress below the program's edge. All other rows stay rejected, most of them because the fix is a one-line change that does not alter the shape of a function or class. The table now says, for each ruff code, whether it is in the default set. Every guide link in this file was fetched on 2026-12-02 and its anchor found in the page's HTML. None was wrong, and the link check at the end of the file lists them.

Eight rules survive the three filters. All eight need a **new smell**: none of the fourteen existing smells describes what they react to. Candidates 1 to 5 each point at one new `idiom` entry with `languages = ["python"]`. Candidates 6 to 8 have a twin in another language's pass and are best written as language-neutral entries with steps per language, as each one says. None of them is an existing smell that only needs a Python-specific entry. The closest case is `manual_collection_loop` with string building, and that case was rejected below because `collection-pipeline` already covers it.

---

## 1. Explicit cleanup instead of a context manager

- **Smell:** `manual_cleanup`
- **Cue:** "a try/finally or a paired call (acquire/release, open/close, connect/close, set/restore, chdir back) that tears down by hand what the unit set up"
- **Weight:** 2
- **Entry:** `context-manager`, kind `idiom`, languages `["python"]`
- **Title:** Context manager for owned resources
- **Summary:** "The unit sets something up and tears it down by hand; move the pair into a context manager so every exit path releases it."
- **Source:** Google 3.11 Files, Sockets, and Similar Stateful Resources (https://google.github.io/styleguide/pyguide.html#311-files-sockets-and-similar-stateful-resources): "The preferred way to manage files and similar resources is using the `with` statement", with `contextlib.closing()` for objects that do not support `with`. PEP 8, Programming Recommendations (https://peps.python.org/pep-0008/#programming-recommendations): use a `with` statement to clean up promptly and reliably, and "Context managers should be invoked through separate functions or methods whenever they do something other than acquire and release resources."
- **Filters:** ruff `SIM115` (open-file-with-context-handler, in the default set) flags only a bare `open()` and a few stdlib openers. Nothing flags a custom setup/teardown pair, a hand-written try/finally, or state that is saved and restored. Writing the context manager means deciding where the resource's lifetime starts and ends, and the unit's body changes shape around that decision. `structured-concurrency` covers the lifetime of tasks, not of resources.

```markdown
# Context manager for owned resources

**Fits when** the unit acquires something (a file, connection, lock, temporary directory, patched global, changed working directory) and releases or restores it by hand, in a `finally` block or as a call at the end that an early return or exception can skip.

**Steps**
1. Name the resource and mark the exact lines that set it up and tear it down. Everything between them is the body.
2. If a library type already supports `with` (or `async with`), use it. If it has a `close()` but no `__exit__`, wrap it in `contextlib.closing()`.
3. Otherwise write a generator function decorated with `contextlib.contextmanager` (or `asynccontextmanager`): setup, then `try: yield resource`, then teardown in `finally`. Give it a name that says what is held, such as `temporary_workdir` or `locked(account)`.
4. Replace the hand-written pair in the unit with one `with` block around the body. When several resources are held, use one `with` with several items or `contextlib.ExitStack`. Do not nest blocks.

**Traps**
- Put teardown in `finally` inside the generator. Code after a bare `yield` is skipped when the body raises.
- Do not hide work other than acquire and release in `__enter__`/`__exit__`. If opening also runs a transaction or sends a message, make that a separate, named call, as PEP 8 asks.
- Do not swallow exceptions in `__exit__` (by returning `True`) unless suppressing them is the point, and then prefer `contextlib.suppress` at the call site.
- A resource that has to outlive the unit (returned, stored on `self`) is not owned by the unit. Move the `with` to the caller that owns it.

**Done when**
- No `finally` block and no explicit release call remains in the unit for that resource.
- Every exit path from the body, including exceptions and early returns, releases it.
```

---

## 2. Exceptions shaped for the code that catches them

- **Smell:** `exception_inspection`
- **Cue:** "an except block that tells failures apart by branching on str(e), e.args, e.errno or a code/status attribute"
- **Weight:** 3
- **Entry:** `exception-hierarchy`, kind `idiom`, languages `["python"]`
- **Title:** Exceptions shaped for their catchers
- **Summary:** "Callers pick failures apart by message or code; raise distinct exception types so each caller catches only the cases it handles."
- **Source:** PEP 8, Programming Recommendations (https://peps.python.org/pep-0008/#programming-recommendations): "Design exception hierarchies based on the distinctions that code catching the exceptions is likely to need, rather than the locations where the exceptions are raised", and prefer the explicit `OSError` subclasses "over introspection of `errno` values". Google 2.4 Exceptions (https://google.github.io/styleguide/pyguide.html#24-exceptions): use built-in exceptions where they fit, and library exceptions must inherit from an existing exception class.
- **Filters:** ruff has rules about how exceptions are raised and caught (`E722` bare-except, `BLE001` blind-except, `B904` raise-without-from-inside-except, `TRY002` raise-vanilla-class, `TRY003` raise-vanilla-args, `TRY004` type-check-without-type-error, `UP024` os-error-alias; all but `B904` and `TRY003` are in the default set). None of them looks at an except body that matches on the message or an error code, and none says which types a module should raise. The fix changes both the raising code and the catcher's except structure, and choosing the distinctions takes judgment. `railway-workflow` replaces exceptions with a result type. This entry keeps exceptions and fixes their shape, so the two are alternatives the judge can weigh, not duplicates.

```markdown
# Exceptions shaped for their catchers

**Fits when** an `except` block decides what happened by reading the exception's message, `args`, `errno` or a code attribute, or when one exception type is raised for failures that callers handle differently.

**Steps**
1. List the branches in the catching code. Each distinct reaction (retry, report to the user, treat as empty, give up) is a distinction the exception types must carry.
2. For each distinction, pick an existing exception that already says it (`FileNotFoundError`, `PermissionError`, `TimeoutError`, `KeyError`, `ValueError`) before inventing one. For `OSError`, use the subclasses instead of `errno`.
3. Where none fits, define a small hierarchy in the module that raises: one base (`PaymentError(Exception)`) and one subclass per distinction (`CardDeclined`, `GatewayUnavailable`). Carry the data the catcher needs as attributes, not inside the message.
4. Change the raising sites to raise the specific type, chaining the original with `raise ... from err`.
5. Rewrite the catcher as one `except` clause per reaction, ordered from specific to general, and delete the string and code checks.

**Traps**
- Design for the catchers, not for where the error comes from. Ten raise sites that all mean "retry later" are one type.
- Do not build a deep tree. One base and a handful of leaves covers most modules.
- Subclass `Exception`, never `BaseException`, and end true error names in `Error` where the name does not already say it.
- If the catcher only logs and re-raises, it needs no distinctions. Leave it alone.

**Done when**
- No `except` body reads `str(e)`, `e.args`, `e.errno` or a code attribute to choose a path.
- Each `except` clause names the type for exactly one reaction.
```

---

## 3. Owned state instead of mutable module globals

- **Smell:** `module_mutable_state`
- **Cue:** "a function that reads and mutates a module-level list, dict, set or object, with or without a `global` statement"
- **Weight:** 3
- **Entry:** `owned-state`, kind `idiom`, languages `["python"]`
- **Title:** Owned state instead of module globals
- **Summary:** "Functions share state through a mutable module global; give the state an owner that is created and passed in explicitly."
- **Source:** Google 2.5 Mutable Global State (https://google.github.io/styleguide/pyguide.html#25-mutable-global-state): "Avoid mutable global state." Where it is warranted, it must be internal (leading `_`), reached through public functions, and its reasons explained in a comment. "Module-level constants are permitted and encouraged."
- **Filters:** ruff `PLW0603` (global-statement, not in the default set) and `PLW0602` (global-variable-not-assigned, in the default set) flag only the `global` keyword, which is needed to rebind a name and not to mutate a container. `_cache[key] = value`, `_registry.append(handler)` and `_client.configure(...)` pass every ruff rule. `RUF012` (mutable-class-default) is the class-level analogue only. Turning the global into owned state changes signatures and who constructs what, and deciding the owner takes judgment. `functional-core-shell` is about I/O and `ddd-aggregate` is about rules living in callers, so neither covers hidden shared state.

```markdown
# Owned state instead of module globals

**Fits when** the unit reads or changes a mutable value that lives at module level (a cache dict, a registry list, a lazily created client, a counter), so its behaviour depends on what earlier calls, possibly from other modules or tests, did to that value.

**Steps**
1. List every function that reads or writes the global. Together they are the state's real interface.
2. Decide the owner. If those functions belong together, make them methods of a small class that holds the state as an attribute. If only one caller needs the state, make it a parameter.
3. Create the owner once, where the application is wired together (a `main()`, a factory, an app object), and pass it to the code that needs it.
4. Delete the module global. Keep a module-level instance only where the guide's exception applies, and then keep it `_private`, reach it through functions, and say why in a comment.

**Traps**
- Replacing a global dict with a global singleton object changes nothing. The point is that the caller decides which instance is used.
- `functools.cache` on a module function is also module state. Make it an attribute of the owner when tests or callers need to reset it.
- Constants are fine. A module-level tuple, frozenset or `Final` value read by many functions is not this smell.
- Do not thread the state through ten layers of calls. If that is what it takes, the owner belongs higher up, closer to where the callers already meet.

**Done when**
- No function in the unit mutates a module-level name.
- A test can create two independent instances of the state and exercise the unit with each.
```

---

## 4. A method instead of a costly property

- **Smell:** `costly_property`
- **Cue:** "a @property or __getattr__ that does I/O, loops over a collection, or changes state"
- **Weight:** 2
- **Entry:** `property-to-method`, kind `idiom`, languages `["python"]`
- **Title:** Method for work that is not attribute access
- **Summary:** "A property hides I/O, real computation or a side effect behind attribute syntax; make it a named method so callers can see the cost."
- **Source:** Google 2.13 Properties (https://google.github.io/styleguide/pyguide.html#213-properties): properties are for cheap, straightforward computation that matches the expectations of plain attribute access, and not for "computations a subclass may ever want to override and extend". PEP 8, Designing for Inheritance (https://peps.python.org/pep-0008/#designing-for-inheritance): keep a property's behaviour "side-effect free" (caching is fine) and "avoid using properties for computationally expensive operations".
- **Filters:** ruff checks only that a property has a valid form (`PLR0206` property-with-parameters, in the default set; `RUF066` property-without-return, not in it). Nothing looks at what the body does. Turning the property into a method changes the class's interface and every call site, and judging "expensive" takes reading. This is the reverse of `functional-core-shell`, which splits decisions from I/O inside a unit, and it does not cover the attribute-syntax problem.

```markdown
# Method for work that is not attribute access

**Fits when** a `@property` (or `__getattr__`) does more than a reader of `obj.name` expects: it calls a database, file or HTTP service, walks a collection, takes a lock, or changes the object or something outside it.

**Steps**
1. Read the property's body and name what it really does: fetch, compute, or mutate.
2. Replace it with a method whose verb says that (`load_orders()`, `compute_total()`, `refresh_token()`), taking any input that was hidden as implicit state as a parameter.
3. If the value is pure, expensive and stable for the object's lifetime, use `functools.cached_property` instead and keep the attribute syntax.
4. Update the call sites. Where a caller read the property several times in a row, read it once into a local.

**Traps**
- `cached_property` is wrong when the value can go stale, as with a remote fetch. Use a method and let the caller hold the result.
- Do not move a property that subclasses override into a method silently. Check for overrides first and change them together.
- A cheap derived value (`full_name` from two fields) is what properties are for. Leave it.
- Keeping a deprecated property that calls the new method makes the cost invisible again. Remove it once the callers are moved.

**Done when**
- Every remaining property in the class is cheap, has no side effects, and does no I/O.
- Each former property's cost is visible at the call site as a method call.
```

---

## 5. Plain declarations instead of power features

- **Smell:** `dynamic_class_magic`
- **Cue:** "a class that defines a custom metaclass, __getattr__/__getattribute__, or __del__, or sets its attributes with setattr in a loop"
- **Weight:** 2
- **Entry:** `explicit-over-magic`, kind `idiom`, languages `["python"]`
- **Title:** Plain declarations instead of power features
- **Summary:** "A class builds or forwards its attributes at run time; declare them so readers, type checkers and tools can see them."
- **Source:** Google 2.19 Power Features (https://google.github.io/styleguide/pyguide.html#219-power-features): "Avoid these features in your code". The list includes custom metaclasses, access to bytecode, on-the-fly compiling, dynamic inheritance, object reparenting, import hacks, reflection (some uses of `getattr()`), modification of system internals and `__del__` methods. Standard library uses such as `abc.ABCMeta`, `dataclasses` and `enum` are fine. Google 3.11 also discourages relying on `__del__` for cleanup.
- **Filters:** ruff flags only redundant forms (`UP001`/`UP050` useless metaclass `type`, `FURB180` meta-class-abc-meta, `B009`/`B010` getattr/setattr with a constant name; all but `FURB180` are in the default set). Nothing flags a custom metaclass, `__getattr__` forwarding, `__del__`, or `setattr` driven by data. Replacing them means choosing the explicit form (a dataclass, a delegate attribute, a decorator-based registry, `__init_subclass__`, a context manager) and reshaping the class. Overlap: when the `setattr` loop copies a raw dict onto `self`, `boundary-parsing` is the better entry, and the trap says so.

```markdown
# Plain declarations instead of power features

**Fits when** a class gets its behaviour from run-time machinery that readers and type checkers cannot follow: a custom metaclass, `__getattr__`/`__getattribute__` forwarding to another object, `__del__` for cleanup, or `setattr(self, name, value)` over a list or dict.

**Steps**
1. Say what the machinery achieves in one sentence: registers subclasses, forwards calls, copies fields, releases a resource.
2. Pick the plain form for that job.
   - For registration or checks on subclasses, use `__init_subclass__` or a class decorator.
   - For forwarding, keep a named attribute (`self._inner`) and write the forwarded methods out, or use a `Protocol` if many types share them.
   - For a fixed set of fields, declare them in a `@dataclass` or with annotated attributes.
   - For cleanup, use a context manager (see `context-manager`), with `weakref.finalize` only as a fallback.
3. Rewrite the class in that form and remove the machinery.
4. Run the type checker. Attributes that were invisible before should now resolve.

**Traps**
- If the `setattr` loop copies a raw dict from outside, the problem is loose input. Use `boundary-parsing` instead.
- Library-facing hooks that a framework requires (an ORM metaclass, a `__getattr__` for lazy module imports) are the guide's allowed exceptions. Leave them alone.
- Writing out forwarded methods can feel verbose. If there are dozens, the wrapper may be the wrong design, and that is a larger change than this card covers.

**Done when**
- Every attribute and method a caller uses is declared in the class body or a base class.
- The class has no custom metaclass, no `__getattr__`, no `__del__` and no data-driven `setattr`.
```


---

## 6. Focused try blocks (added in the re-run, 2026-12-02)

- **Smell:** `wide_try`, the smell the TypeScript pass proposed (`style-catalog/typescript.md`, section 1.2), with `"python"` added to its `languages`
- **Cue:** "a try block of 5 or more statements in which only 1 or 2 calls can throw what the catch handles" (the TypeScript cue, unchanged)
- **Weight:** 2
- **Entry:** `focused-try`, kind `idiom`, languages `["typescript", "python"]`
- **Title:** Focused try blocks
- **Summary:** "A try wraps far more than can throw; shrink it to the calls the catch is for, so the reader sees what fails and how."
- **Source:** PEP 8, Programming Recommendations (https://peps.python.org/pep-0008/#programming-recommendations): "for all try/except clauses, limit the try clause to the absolute minimum amount of code necessary. Again, this avoids masking bugs", with an example that moves the work into the `else:` clause. Google 2.4 Exceptions (https://google.github.io/styleguide/pyguide.html#24-exceptions): "Minimize the amount of code in a try/except block."
- **Filters:** ruff `PLW0717` (too-many-statements-in-try-clause, https://docs.astral.sh/ruff/rules/too-many-statements-in-try-clause/) is in preview since 0.15.14 and not in the default set, and `TRY300` (try-consider-else, https://docs.astral.sh/ruff/rules/try-consider-else/) is not in the default set either. Under the narrow reading nothing a team sees by default flags a wide try, so the first pass's rejection no longer holds. Narrowing the try means deciding which call the handler is really for, carrying a result out of the block or into an `else:` clause, and sometimes splitting one handler into two, so it changes the function's shape and takes judgment. `railway-workflow` covers several early exits interleaved with work, and `exception-hierarchy` (candidate 2) covers the types raised, not how much code the try wraps.
- **Can the TypeScript card simply list Python?** Not unchanged. Its step 1, step 3 and most of its traps are language-neutral, but step 2 carries the result out with a `const` or `let`, and step 4 is TypeScript-only (`assertIsError`, `new Error('…', {cause: e})`). Python has a better place for the work that follows the risky call, the `else:` clause, and chains with `raise … from err`. The recommendation is one `focused-try` entry with both languages in `languages` and one card whose steps 2 and 4 carry a line per language, the way `structured-concurrency` names a construct per language. The draft below is the Python reading of that card, written so its steps can be merged into the TypeScript draft line by line.

```markdown
# Focused try blocks

**Fits when** a `try` block wraps many statements, only a few of which can raise what its `except` handles, so the reader cannot tell which call the handler is for, or one `except` handles failures from unrelated calls.

**Steps**
1. List the calls inside the `try` that can raise, and for each, what the `except` does with its failure.
2. Move every statement that cannot raise out of the `try`: before it if it prepares input, into the `else:` clause if it uses the result and should run only when nothing was raised, and after the whole statement if it runs either way.
3. If two calls need different handling, give each its own `try`, or move each into a helper that handles its own failure.
4. In each `except`, catch the narrowest type that the remaining call raises, and when re-raising as another type, chain it with `raise NewError(...) from err`.

**Traps**
- A `return` inside the `try` hides the success path among the risky calls. Move it to `else:`.
- Do not split a `try` inside a loop into one per iteration when one around the whole loop reads better and the handler is the same.
- A handler that turns the failure into a return value in several places is a railway shape, not this one.
- Leave a short `try` alone when moving code out would need a temporary variable that makes it harder to read.

**Done when**
- Every statement left inside a `try` can raise something its `except` handles.
- Each `except` handles failures from one kind of call, and re-raises keep the original with `from`.
```

---

## 7. Named choices instead of boolean flags (added in the re-run, 2026-12-02)

- **Smell:** `boolean_flag_parameters`, the smell the C# pass proposed (`style-catalog/csharp.md`, section 1.3), with `"python"` added to its `languages`
- **Cue:** "a function with 2 or more bool parameters, or one bool parameter that selects between two different behaviours in the body"
- **Weight:** 2
- **Entry:** `flag-arguments`, kind `idiom`, languages `["python"]`, or the Python steps of a neutral entry shared with `csharp-enum-over-bools` (see below)
- **Title:** Named choices instead of boolean flags
- **Summary:** "Callers steer the function with bare True and False; split it, or give the choice a name with an Enum or a keyword-only argument."
- **Source:** Neither PEP 8 nor the Google Python Style Guide states this rule. Both pages were searched on 2026-12-02 and neither says anything about boolean parameters. The source is the rationale in ruff's own rule pages, `FBT001` boolean-type-hint-positional-argument (https://docs.astral.sh/ruff/rules/boolean-type-hint-positional-argument/) and `FBT002` boolean-default-value-positional-argument (https://docs.astral.sh/ruff/rules/boolean-default-value-positional-argument/): a positional boolean is unclear at the call site and limits the function to two behaviours, so "consider refactoring into separate implementations for the True and False cases, using an `Enum`, or making the argument a keyword-only argument". The language-neutral version is Fowler's flag argument, and the C# pass cites the Framework Design Guidelines for the same rule.
- **Filters:** `FBT001`, `FBT002` and `FBT003` (boolean-positional-value-in-call, https://docs.astral.sh/ruff/rules/boolean-positional-value-in-call/) are in ruff's `pedantic` category and not in the default set, so the first pass's rejection no longer holds. The shape filter passes only for part of the rule. When the flag is a true toggle and the only problem is a bare `True` at the call site, the fix is to put a `*` before it, which is mechanical and does not need this card. When the flag selects between two different behaviours, or several flags combine into modes, the fix splits the function or introduces an `Enum`, changes the signature and every call site, and choosing between those takes judgment. The cue is written for that second case. No existing entry touches signatures: `decision-table` is about outcomes computed from inputs, not about what callers pass in.
- **Idiom or neutral entry?** This is the parameter group from the combined write-up. The Python fix is the C# fix with `Enum` in place of an `enum` and keyword-only arguments in place of named arguments, so the recommendation is one neutral entry for flag arguments, with a step per language, and not a Python idiom. TypeScript's `options-object` and Go's `go-option-struct` react to optional knobs without a natural order, which is a different smell, so this supports the write-up's idea of two neutral parameter smells rather than one.

```markdown
# Named choices instead of boolean flags

**Fits when** a function takes two or more `bool` parameters, or one `bool` that makes the body do a different thing, and call sites read as `export(report, True, False)`.

**Steps**
1. For each flag, read what the body does with it. A flag that picks between two different operations is a split. Flags that together pick one of several modes are an `Enum`. A flag that only toggles a detail of one operation is a keyword-only option.
2. For a split, write one function per operation with a name that says it (`round_up`, `round_down`), and move shared code into a private helper they both call.
3. For modes, define an `Enum` whose members name the modes and take one parameter of that type. Where the modes are independent options that combine, use `enum.Flag`.
4. For a toggle that stays, make it keyword-only by putting `*` before it, with a default, so every caller has to write its name.
5. Update every call site, and delete the branches on the old flags.

**Traps**
- Do not turn a single toggle into an `Enum` with two members named `YES` and `NO`. Keyword-only is enough.
- A method that overrides a base class or implements a protocol cannot change its signature alone. Change the base and every implementation together, or leave it.
- A function that forwards a flag to another function is not the smell. Fix the function that branches on it.
- Splitting must not copy the shared body twice. If the two operations share most of their code, keep one private function with the flag and make the public pair thin wrappers.

**Done when**
- No call site passes a bare `True` or `False` by position to the unit.
- Each public function does one operation, and any remaining choice is named by an `Enum` member or a keyword.
```

---

## 8. Catch-all handlers only at an isolation point (added in the re-run, 2026-12-02)

- **Smell:** `swallowed_catch_all`
- **Cue:** "an except Exception (or BaseException) inside business logic that logs the error and then returns a default, returns None, or carries on"
- **Weight:** 3
- **Entry:** `isolation-point`, kind `idiom`, languages `["python"]`, or the Python steps of a neutral entry shared with the C# catch-all candidate (see below)
- **Title:** Catch-all only at an isolation point
- **Summary:** "A deep handler catches everything, logs it and carries on; catch only the failures the unit expects and leave the rest to one handler at the program's edge."
- **Source:** Google 2.4 Exceptions (https://google.github.io/styleguide/pyguide.html#24-exceptions): "Never use catch-all `except:` statements, or catch `Exception` or `StandardError`, unless you are re-raising the exception, or creating an isolation point in the program where exceptions are not propagated but are recorded and suppressed instead, such as protecting a thread from crashing by guarding its outermost block." PEP 8, Programming Recommendations (https://peps.python.org/pep-0008/#programming-recommendations): catch specific exceptions where possible, and use a broad handler when it logs the traceback or re-raises after cleanup. PEP 8 is looser than Google here, since it accepts any handler that logs. The card follows Google, because logging does not make the swallowed failure visible to the caller that needed to know.
- **Filters:** This is the part of the first pass's "bare/blind except" row that the narrow reading lets through. `E722` (bare-except) and `BLE001` (blind-except, https://docs.astral.sh/ruff/rules/blind-except/) are both in the default set, so a bare `except:` and an `except Exception:` that neither logs nor re-raises are covered, and those cases stay rejected. But `BLE001` exempts any handler that re-raises or that logs "with `exc_info` enabled", such as `logging.exception(...)`, as "a common pattern for propagating exception traces". A handler that calls `logger.exception(...)` and then returns `None` deep in a unit therefore passes ruff's defaults, and it is exactly the case the Google guide allows only at an isolation point. Fixing it means deciding which failures the unit really expects, narrowing the handler to those, letting the rest propagate, and often adding or relying on one handler at the edge (a request handler, a worker loop, `main`). That changes the unit's failure behaviour and its callers' and takes judgment. `railway-workflow` reacts to three or more early exits, `exception-hierarchy` to handlers that inspect messages, and `focused-try` to the size of the try, so none covers a single handler that swallows everything.
- **Idiom or neutral entry?** The C# re-run is expected to add catch-all handlers (`catch (Exception)` deep in a unit, CA1031) as a candidate under the same narrow reading, as the combined write-up says. The fix is the same in both languages, narrow the handler and move the catch-all to the edge, so the recommendation is one neutral smell and entry with a step per language. This belongs to the error-matching group that is decided after the re-runs.

```markdown
# Catch-all only at an isolation point

**Fits when** a handler inside the unit catches `Exception` (or `BaseException`, or uses a bare `except:`), logs the failure, and then returns a default, returns `None` or carries on, so callers cannot tell a real result from a swallowed error.

**Steps**
1. List what the code in the `try` can actually raise and which of those failures the unit expects as part of normal work (a missing file, a timeout, a parse error on user input).
2. Narrow the handler to those types, one `except` clause per reaction, and keep the fallback value only for them.
3. Let everything else propagate. Remove the catch-all from the unit.
4. Find the isolation point that should record unexpected failures: the request handler, the worker or thread loop, the CLI's `main`. If it has no handler, add one there that logs with the traceback and decides what the outside sees.
5. Check the unit's callers. Where they relied on `None` meaning "something broke", have them handle the specific exceptions from step 2 instead.

**Traps**
- The outermost block of a thread, task, request or job is the isolation point the guide allows. A catch-all there is not this smell.
- A catch-all that re-raises, or that wraps and re-raises with `raise ... from err`, does not swallow anything. Leave it.
- Do not replace `except Exception` with a long tuple of every exception the code might raise. If the unit cannot name what it expects, it expects nothing and should not catch.
- Plugin hosts and callbacks into third-party code are sometimes isolation points by design. Say so in a comment rather than removing the handler.

**Done when**
- The unit catches only exceptions it names, and each one has a deliberate reaction.
- Unexpected failures reach one handler at the program's edge, which logs them with the traceback.
```

---

## Rejected, with reason

The re-run on 2026-12-02 decided every row again under the narrow reading. "Default" means the code appears in ruff's Default Rules page as fetched that day. A row whose ruff code is not in the default set is rejected only for the reason given in the last column.

| Rule | Source | ruff codes, and whether in the default set | Why it is rejected |
|---|---|---|---|
| No mutable default arguments | Google 2.12 | `B006` mutable-argument-default and `B008` function-call-in-default-argument: both default | Covered by default. It would also fail the shape filter, since the fix is a one-line `None` default. |
| Mutable class or dataclass defaults | Google 2.12 (by extension) | `RUF012`, `RUF008`, `RUF009`: all default | Covered by default, and a one-line `field(default_factory=...)` fix. |
| Bare `except` / catch-all `Exception` | PEP 8 Prog. Rec.; Google 2.4 | `E722` bare-except and `BLE001` blind-except: both default | Covered by default for a bare `except:` and for a broad handler that neither logs nor re-raises. The log-and-suppress case that `BLE001` exempts survives as candidate 8. |
| Keep `try` to the minimum | PEP 8 Prog. Rec.; Google 2.4 | `PLW0717` (preview) and `TRY300`: neither default | No longer rejected. Survives as candidate 6. |
| `raise X from Y` for chaining | PEP 8 Prog. Rec. | `B904` raise-without-from-inside-except: not default | Fails the shape filter: adding `from err` to a raise is a one-line change. It appears as a step in candidates 2, 6 and 8. |
| No `return`/`break`/`continue` in `finally` | PEP 8 Prog. Rec. | `B012` jump-statement-in-finally and `SIM107`: both default | Covered by default. |
| Don't use `assert` for validation | Google 2.4 | `S101` assert: not default | Fails the shape filter: turning an `assert` into `if ...: raise ValueError(...)` is a local rewrite. Where the checks repeat or guard loose input, `repeated_guards` and `boundary-parsing` already cover it. |
| `errno` introspection vs `OSError` subclasses (alone) | PEP 8 Prog. Rec. | `UP024` os-error-alias: default, but covers only the alias part | Folded into candidate 2. |
| Consistent return statements | PEP 8 Prog. Rec. | `RET503` implicit-return and `RET502`: not default | Fails the shape filter: adding an explicit `return None` is a one-line change. |
| `isinstance` instead of type comparison | PEP 8 Prog. Rec. | `E721` type-comparison: not default | Fails the shape filter: a one-expression rewrite. Type switches over many classes are `lookup_switch` or `state_dispatch`. |
| `is None`, no `== True`, falsy empty sequences | PEP 8 Prog. Rec.; Google 2.14 | `E711`, `E712` and `PLC1802` len-test: not default | Fails the shape filter: one-expression rewrites. |
| `startswith`/`endswith` instead of slicing | PEP 8 Prog. Rec. | `PIE810`: default, covers the multi-call form | Covered by default for the multi-call form, and otherwise a one-line rewrite with no change of shape. |
| `def` instead of an assigned lambda; trivial lambdas | PEP 8 Prog. Rec.; Google 2.10 | `E731` lambda-assignment, `PLW0108` unnecessary-lambda and `FURB118` reimplemented-operator: not default | Fails the shape filter: a one-line rewrite. |
| Implement all six rich comparisons or `total_ordering` | PEP 8 Prog. Rec. | `PLW1641` eq-without-hash: not default, and only the related hash case | Fails the shape filter: adding one decorator is mechanical. |
| Avoid `global` / rebinding globals | Google 2.5 | `PLW0603` global-statement: not default; `PLW0602`: default | Covered by candidate 3, whose cue includes functions that use a `global` statement. Not a separate rule. |
| Open files with `with` | Google 3.11 | `SIM115`: default | Covered by default. Custom resources survive as candidate 1. |
| Iterate dicts directly, no `.keys()` | Google 2.8 | `SIM118` in-dict-keys: default | Covered by default. |
| Don't mutate a container while iterating it | Google 2.8 | `B909` loop-iterator-mutation (preview) and `PLW2901` redefined-loop-name: not default | Fails the shape filter in its common fix, iterating over a copy, which is one line. Building a new collection instead is `collection-pipeline`. |
| Comprehensions: one `for`, one filter | Google 2.7 | none | Covered by `collection-pipeline` (step 4 and the "do not chain so far" trap). See open question 2. |
| Build strings with `''.join`, not `+=` in a loop | PEP 8 Prog. Rec.; Google 3.10 | none | Covered by `collection-pipeline` (manual accumulator). |
| Manual list/dict building | (general) | `PERF401` and `PERF403`: not default | Covered by `manual_collection_loop` and `collection-pipeline`. |
| Trivial getters/setters → public attribute | Google 2.13, 3.15; PEP 8 Designing for Inheritance | `B903` class-as-data-structure (preview): not default | Small and mostly mechanical, and it pulls against `ddd-aggregate`, which closes setters that have rules. |
| Avoid `staticmethod`; `classmethod` only for named constructors | Google 2.17 | `PLR6301` no-self-use: not default | Fails the shape filter: moving a function to module level is mechanical. |
| Nested functions only to close over locals | Google 2.6 | none | Mechanical lift with low value, too small to be a decision. |
| Conditional expressions only when simple | Google 2.11 | `SIM108`: not default, and pushes the other way | Formatting and readability. |
| Executable code in `main()` behind `__name__` guard | Google 3.17 | none | Concerns module top level, not a function or class, so it is outside a crossroads unit. |
| Function length about 40 lines | Google 3.18 | `PLR0915` too-many-statements: not default | Covered by the existing smell `long_function`. |
| Boolean positional flags | ruff `FBT` rule pages (no guide rule) | `FBT001`–`FBT003`: not default | No longer rejected. The case where a flag selects behaviour survives as candidate 7. The plain toggle, fixed by a keyword-only `*`, still fails the shape filter. |
| Annotate public APIs; avoid `Any` | Google 2.21, 3.19 | `ANN401`: not default | Fails the shape filter: adding annotations does not change a function's shape, and type checkers own it. The structural case is `raw_input_types` → `boundary-parsing`. |
| Circular imports caused by typing | Google 3.19.14 | none | Component-level (the survey's territory), not one function or class. |
| Generators with "Yields:" docs and resource cleanup | Google 2.9 | none | Docstring style. The cleanup half is candidate 1. |
| Threads: `queue.Queue` instead of shared state and locks | Google 2.18 | `PLW2101` useless-with-lock: default, but covers only a useless lock | Held back, not rejected by a filter. It changes shape, but it is rare in the surveyed repositories and sits next to `structured-concurrency`. See open question 3. |
| Logging with a pattern, not an f-string | Google 3.10.1 | `G004` logging-f-string and `RUF065` logging-eager-conversion: not default (`G010`, `G101`, `G201`, `G202` are default but check other forms) | Fails the shape filter: a one-line formatting change. |
| Imports, naming, whitespace, docstrings, line length | PEP 8 layout and naming; Google 3.1–3.16 | various | Formatting, naming or docstring style. |

## Link check, 2026-12-02

Every link in this file was fetched on 2026-12-02. For the two style guides the raw HTML was searched for the anchor id, and for the ruff pages the page returned HTTP 200 with the named rule. All links resolved, and none had to be changed. The Google guide carries both the numbered ids used here (`24-exceptions`) and older ones (`s2.4-exceptions`); for section 2.5 it also has `25-global-state` and `s2.5-global-state`, but `25-mutable-global-state` exists too, so the link stands.

| Link | Checked |
|---|---|
| https://peps.python.org/pep-0008/ | page found |
| https://peps.python.org/pep-0008/#programming-recommendations | anchor found |
| https://peps.python.org/pep-0008/#designing-for-inheritance | anchor found |
| https://google.github.io/styleguide/pyguide.html | page found |
| https://google.github.io/styleguide/pyguide.html#24-exceptions | anchor found |
| https://google.github.io/styleguide/pyguide.html#25-mutable-global-state | anchor found |
| https://google.github.io/styleguide/pyguide.html#213-properties | anchor found |
| https://google.github.io/styleguide/pyguide.html#219-power-features | anchor found |
| https://google.github.io/styleguide/pyguide.html#311-files-sockets-and-similar-stateful-resources | anchor found |
| https://docs.astral.sh/ruff/rules/ | page found |
| https://docs.astral.sh/ruff/default-rules/ | page found, default `select` read |
| https://docs.astral.sh/ruff/rules/too-many-statements-in-try-clause/ | page found, `PLW0717`, preview |
| https://docs.astral.sh/ruff/rules/try-consider-else/ | page found, `TRY300` |
| https://docs.astral.sh/ruff/rules/blind-except/ | page found, `BLE001`, logging exemption confirmed |
| https://docs.astral.sh/ruff/rules/boolean-type-hint-positional-argument/ | page found, `FBT001` |
| https://docs.astral.sh/ruff/rules/boolean-default-value-positional-argument/ | page found, `FBT002` |
| https://docs.astral.sh/ruff/rules/boolean-positional-value-in-call/ | page found, `FBT003` |

## Open questions

1. **Cross-language versus Python-only smells.** `manual_cleanup` and `exception_inspection` have close relatives in C# (`using`/`IDisposable`, catch filters on `HResult` or message) and in TypeScript (`try/finally` around a resource, `err.message.includes`). If the C# and TypeScript passes find the same rules, these smells could become language-neutral with an idiom entry per language, rather than Python-only smells. That choice affects how the `languages` field on smells is used in step 3 of item 10. Since 2026-12-02 the decisions in `crossroads-style-catalog.md` have made shared module state (candidate 3) and accessors that do work (candidate 4) neutral entries, and left the error-matching group (candidates 2 and 8) and the parameter group (candidate 7) to be decided after the re-runs. The re-run adds `focused-try` (candidate 6) as a third shared case, with TypeScript.
2. **Overly dense comprehensions.** Google 2.7 forbids comprehensions with several `for` clauses or filters, and ruff does not check this. Today `collection-pipeline` only mentions it as a trap. Should it become its own smell (`dense_comprehension`, weight 1) pointing back at `collection-pipeline`, or at a new "named generator function" idiom? I left it out because the fix is the existing card read in reverse, and an idiom entry here would likely be judged `same` as the open track.
3. **Threading hand-off.** Google 2.18's `queue.Queue` rule passes all three filters on paper. I held it back because shared-state threading is uncommon in the repositories the survey reads, so it would rarely be picked and would not reach the three decisions the done check needs. Is the reviewer happy to leave it out, or to add it later if a run reports `other:shared-thread-state`?
4. **Candidate 4 against the open track.** `property-to-method` is the entry most likely to be judged `same` as the open proposal, since the fix is well known. It is a good early test of the removal rule in item 10's fourth step. If the catalog should start smaller, it is the first to drop.
