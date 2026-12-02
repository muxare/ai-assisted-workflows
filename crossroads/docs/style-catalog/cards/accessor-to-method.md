# Draft card: `accessor-to-method`

Draft for plan item 10, written on 2026-12-02. Nothing here is in the live catalog. It merges the Python draft `property-to-method` (`../python.md`, section 4) and the C# draft `csharp-method-over-property` (`../csharp.md`, section 1.4), and was first drafted with TypeScript steps that no pass had drafted. TypeScript was dropped from the entry on 2026-12-02; see the decision at the end.

| Field | Value |
|---|---|
| Smell | `costly_accessor` (new; replaces the draft smells `costly_property` and `heavy_property_getter`) |
| Cue | `"a property getter that does I/O, waits on or starts async work, throws, changes state, or builds a new collection on each read"` |
| Weight | 2 |
| Entry | `accessor-to-method` |
| Kind | `idiom` |
| Languages | `["python", "csharp"]` |
| Also pointed at by | `unstructured_concurrency`, for C# (`.Result` or `.Wait()` inside a getter), as decided in `../../crossroads-style-catalog.md` |

Sources:

- **Python.** Google Python Style Guide, 2.13 Properties, https://google.github.io/styleguide/pyguide.html#213-properties : properties are for cheap, straightforward computation that matches what a reader expects of plain attribute access. PEP 8, Designing for Inheritance, https://peps.python.org/pep-0008/#designing-for-inheritance : keep a property's behaviour side-effect free (caching is fine) and avoid properties for computationally expensive operations. Both links were checked by the Python pass on 2026-12-02.
- **C#.** Framework Design Guidelines, Property Design, https://learn.microsoft.com/dotnet/standard/design-guidelines/property : properties should be seen as smart fields, and a getter that can throw should probably be a method. Framework Design Guidelines, Guidelines for Collections, https://learn.microsoft.com/dotnet/standard/design-guidelines/guidelines-for-collections : do not return snapshot collections from properties, and do not use array properties that must return a new array on each read. Both links were checked by the C# pass on 2026-12-02.
- **TypeScript (not listed, kept for when it is re-added).** Google TypeScript Style Guide, Getters and setters, https://google.github.io/styleguide/tsguide.html#getters-and-setters (anchor confirmed in the page HTML on 2026-12-02): "The getter method must be a pure function (i.e., result is consistent and has no side effects: getters must not change observable state)." The guide is silent on a getter's cost, on getters that do I/O or return a promise, and on getters that throw; the card's TypeScript steps for those cases rest on the purity rule alone, not on a cited sentence.

## Card

````markdown
# Method, not accessor, for work

**Fits when** reading a property does more than a reader of `obj.name` expects: it calls a database, file or HTTP service, waits on or starts asynchronous work, throws for a precondition, changes state, or builds a new collection each time it is read.

**Steps**
1. For each costly accessor, name what it does in a verb phrase: fetch, compute, snapshot or mutate. That phrase is the method name (`load_orders()`, `GetSnapshot()`).
2. Replace the accessor with that method, and take any input that was hidden as implicit state as a parameter. A `@property` becomes a plain method in Python, and a property becomes a method in C#.
3. If the work waits on something, make the method asynchronous and remove the wait: `async def` in Python, and `async Task<T> XAsync(CancellationToken ct)` in C# in place of `.Result` or `.Wait()`.
4. If the value is pure, expensive and stable for the object's lifetime, compute it once and keep the property over the stored value: `functools.cached_property` in Python, `Lazy<T>` or a field set in the factory in C#. Choose either the cache or the method, not both.
5. A property that returns a fresh copy of a collection either returns a read-only view of the live collection, or becomes a method that says it returns a snapshot. In C# the view is `IReadOnlyList<T>` or `ReadOnlyCollection<T>`; in Python a `tuple` or a `Sequence` view.
6. Change the callers. Where a caller read the accessor several times in a row or inside a loop, call the method once and keep the result in a local.

**Traps**
- A cheap derived value (`full_name` from two fields) is what properties are for. Leave it.
- Do not add a cache to keep the property shape when the value depends on outside state that can change, such as a remote fetch. A method that is honest about the cost is better.
- In C#, a `.Result` in a getter cannot be fixed by making the caller asynchronous while it stays a property. Move the wait into an async method, or load the value once in an async factory and keep a stored property.
- Check for overrides before moving a property: a subclass that overrides it, or in C# an interface that declares it, must change together with it.
- Serializers, data binding and templates read properties. If the property is part of a DTO, view model or component binding, keep it as a stored value set by the code that loads it.
- In C#, indexers may throw for a bad argument; the guidelines exempt them, so leave them.
- Keeping a deprecated property that calls the new method makes the cost invisible again. Remove it once the callers have moved.

**Done when**
- Every remaining accessor in the type is a cheap read with no I/O, no waiting, no side effect and no throw.
- No `.Result` or `.Wait()` is left inside an accessor.
- Work and snapshots are reached through methods whose names say what they do.
````

## Merge notes

The title comes from the C# draft ("Method, not property, for work") with "property" changed to "accessor", because TypeScript calls the construct a getter or accessor and the entry name already says "accessor". The **Fits when** sentence opens with the Python draft's framing, "more than a reader of `obj.name` expects", because it states the principle all three guides share, and then lists the C# draft's concrete cases (waiting on a task, throwing, building a new collection), which are more countable than the Python draft's "walks a collection" or "takes a lock".

Steps 1, 2 and 6 are the common core of both drafts: name the work, replace the accessor with a method, and hoist repeated reads at the call sites. Taking hidden input as a parameter comes from the Python draft. Step 3 is the C# draft's async step, generalised to all three languages and made its own step, because the catalog doc decided that `unstructured_concurrency` will also point at this entry for a C# `.Result` in a getter. When the card is picked for that smell, step 3 and the matching trap and done check are what make it a real alternative to `structured-concurrency`, whose step 4 ("make the caller asynchronous") cannot be done for a property. Step 4 merges the Python `cached_property` step with the C# cache step, and keeps the C# draft's rule "the cache or the method, not both". Step 5 is the C# collection step, which the Python draft did not have; the Python and TypeScript forms of a read-only view are my additions.

The TypeScript steps are new. A TypeScript getter cannot be declared `async`, and TypeScript has no way to block on a promise, so the TypeScript version of the C# `.Result` problem is a getter that returns a promise or kicks off a fetch on each read; step 3 names that. The cache form in TypeScript is a `readonly` field, which is also what the Google guide recommends in place of a pass-through getter. The citation for TypeScript is the guide's "Getters and setters" section, which requires getters to be pure and not change observable state. That covers the "changes state" part of the cue and arguably the "I/O" part, since a getter that reads a remote value is not consistent across calls. It does not cover a getter that is only expensive or that throws; the guide says nothing about cost or exceptions in accessors, and the card does not claim it does.

No linter at its default or recommended setting covers this in TypeScript. In ESLint's recommended set, `getter-return` only requires a getter to return a value, and `no-setter-return` only forbids a setter returning one; `accessor-pairs` and `grouped-accessor-pairs` are not recommended and check only pairing and placement. In typescript-eslint, `class-literal-property-style` (stylistic) flags a getter that returns a literal and wants a `readonly` field, which is the cheap case this card leaves alone, and `related-getter-setter-pairs` (strict-type-checked) checks only that the getter's type is assignable to the setter's parameter. None of them looks at what the getter's body does. These were read from the rule pages on 2026-12-02; the full contents of the typescript-eslint config files were not fetched, so a rule listed only in a config file and not mentioned on its own page could have been missed.

Dropped from the Python draft: `__getattr__` in the cue and the **Fits when** line. A `__getattr__` that forwards or computes attributes dynamically is what the Python idiom `explicit-over-magic` (`dynamic_class_magic`) reacts to, and keeping it here would make two entries fire on the same method for different reasons. Also dropped: "takes a lock" as a separate case, since it is covered by "waits on" in practice and is hard to count. Kept from both drafts in the traps: leave cheap derived values alone, no cache over changeable outside state, check overrides, check serializers and bindings, and remove deprecated forwarding properties. The C# indexer exemption is kept as the one language-specific trap that has no counterpart elsewhere.

Decisions, 2026-12-02. TypeScript is dropped from `languages`. Its only support is the guide's "getters must be pure", a rule the TypeScript pass had itself rejected as rare and a local edit, and costly getters are uncommon in TypeScript, so listing it would have put the weakest entry in the first TypeScript batch. The TypeScript lines were taken out of the card; they were: `computeTotal()` in step 1, a `get` accessor becoming a method in step 2, `async` in place of a getter that returns a promise or starts a fetch in step 3, a `readonly` field set in the constructor or factory in step 4, and `ReadonlyArray<T>` in step 5. Re-add them, and TypeScript, if a run reports such a getter. The kind is `idiom`, decided on 2026-12-02: in `lib/crossroads/config.py` the kind is only a required label and no code branches on it, while the scoping by language is done by `languages`, so a language-neutral entry is an idiom whose `languages` list has more than one language.

The open questions as written before those decisions: first, the TypeScript pass rejected "Getters must be pure" (`../typescript.md`, rejected table) as rare and a local edit, while the catalog doc lists TypeScript in this entry's languages and puts it in the first TypeScript batch. The two positions should be reconciled before the card lands: either TypeScript stays listed on the strength of the purity rule and the promise-returning getter case, or it is dropped until a run reports such a getter. Second, the Python draft noted this entry is the one most likely to be judged `same` as the open track, because the fix is well known; that still holds for the merged card. Third, the kind is `neutral` as the brief asked, but the live catalog's `kind` values today are `strategy`, `structure` and `idiom`, so whether `neutral` is a new kind value or a label for an idiom without a language prefix needs settling in the code change.
