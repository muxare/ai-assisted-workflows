# Draft card: `named-modes`

Draft for plan item 10, written on 2026-12-02. Nothing here is in the live catalog. It merges the C# draft `csharp-enum-over-bools` (`../csharp.md`, section 1.3) and the Python draft `flag-arguments` (`../python.md`, section 7), which both propose the smell `boolean_flag_parameters`.

| Field | Value |
|---|---|
| Smell | `boolean_flag_parameters` |
| Cue | `"a function with 2 or more bool parameters, or one bool parameter that selects between two different behaviours in the body"` |
| Weight | 2 |
| Entry | `named-modes` |
| Kind | `idiom` |
| Languages | `["csharp", "python"]` |

Sources:

- **C#.** Framework Design Guidelines, Parameter Design, "Choosing Between Enum and Boolean Parameters", https://learn.microsoft.com/dotnet/standard/design-guidelines/parameter-design#choosing-between-enum-and-boolean-parameters : use enums if a member would otherwise have two or more Boolean parameters; do not use Booleans unless you are sure there will never be a need for more than two values; Booleans are fine for constructor parameters that only initialise a two-state property. Checked by the C# pass on 2026-12-02.
- **Python.** This half of the entry rests on a linter's documentation, not on a style guide. Neither PEP 8 nor the Google Python Style Guide states the rule; the Python pass searched both on 2026-12-02. The source is the rationale on ruff's rule pages `FBT001`, https://docs.astral.sh/ruff/rules/boolean-type-hint-positional-argument/ , `FBT002`, https://docs.astral.sh/ruff/rules/boolean-default-value-positional-argument/ , and `FBT003`, https://docs.astral.sh/ruff/rules/boolean-positional-value-in-call/ , which suggest separate implementations, an `Enum`, or a keyword-only argument. None of the three is in ruff's default set.

## Card

````markdown
# Named modes instead of boolean flags

**Fits when** a function takes two or more `bool` parameters, or one `bool` that makes the body do a different thing, and call sites read as `Export(report, true, false)`.

**Steps**
1. For each flag, read what the body does with it, and sort it: a flag that picks between two different operations, flags that together pick one of several modes of the same operation, and a flag that is an independent option or a plain toggle.
2. A flag that picks a different operation becomes two functions with names that say which (`RoundUp`, `round_down`). Shared code moves to a private helper they both call.
3. Flags that pick a mode become one enum with a member per mode, and the function takes one parameter of that type: an `enum` in C#, an `enum.Enum` in Python. Name the members after the behaviour, and give impossible combinations of the old flags no member.
4. Flags that are independent options that combine become a flags enum: a `[Flags]` enum with a `None = 0` member in C#, an `enum.Flag` in Python. Where options carry values besides on and off, use a small options record in C# or a dataclass in Python.
5. A plain toggle that stays a `bool` must be named at every call site. In Python, make it keyword-only by putting `*` before it, with a default. C# cannot require a named argument, so a toggle stays only where it is truly two-state and does not change the operation.
6. Change every call site and delete the branches on the old flags. If the function is public API, keep the old signature as a deprecated forwarder (`[Obsolete]` in C#, a `DeprecationWarning` in Python) until its callers have moved.

**Traps**
- A constructor `bool` that only stores a two-state value is fine. Leave it.
- Do not turn a single toggle into an enum with two members named `Yes` and `No`, and do not turn two booleans into four members when only three combinations are valid. Model the valid ones.
- A method that overrides a base class, implements an interface or satisfies a protocol cannot change its signature alone. Change the base and every implementation together, or leave it.
- A function that only forwards a flag to another function is not the smell. Fix the function that branches on it.
- Splitting must not copy the shared body twice. If the two operations share most of their code, keep one private function with the flag and make the public pair thin wrappers.
- Named arguments in C# (`Export(report, recursive: true)`) make one call site readable but leave the shape as it is. They are not the fix when the flag changes the operation.
- In C#, validate an enum argument in a public method: the runtime accepts any integer cast to the enum. The guidelines advise against `Enum.IsDefined` for that check; compare against the defined members.

**Done when**
- No call site passes a bare `true` or `false` by position to choose behaviour.
- Each public function does one operation, and any remaining choice is named by an enum member or, in Python, a keyword.
````

## Merge notes

The two drafts were already close: the Python pass wrote its draft with the C# draft in front of it and reused its cue word for word, so the merged cue is that cue with "method" changed to "function", the more neutral word. The weight is 2 in both drafts and stays 2. The title combines the C# draft's "instead of flag booleans" with the entry name; "named modes" was chosen by the catalog doc and describes the result in both languages.

Step 1 is the Python draft's sort into three kinds, which is clearer than the C# draft's because it names the plain toggle as its own kind; the C# draft folded toggles into independent options. Steps 2, 3 and 4 merge the C# and Python steps for split, mode enum and flags enum, naming the construct per language in the way `structured-concurrency` does. "Name the members after the behaviour" and "impossible combinations have no member" come from the C# draft. The options record or dataclass for options with values comes from the C# draft; the Python form is my addition.

Step 5 is where the two languages genuinely diverge, so it carries a line per language rather than one shared sentence. Python can force a name at the call site with a keyword-only marker, which the Python draft made a step. C# cannot force a named argument, and the C# draft lists named arguments as a trap rather than a fix. The merged step says that, and leans on the Framework Design Guidelines for when a C# `bool` may stay. Step 6 merges the call-site steps; the C# draft kept an `[Obsolete]` forwarder for public API, and I added the Python equivalent so the step reads the same in both languages.

The traps are the union of both drafts with duplicates merged. The C# constructor trap is generalised to "a constructor `bool` that only stores a two-state value", which also fits a Python `__init__` or dataclass field. The two "do not over-model" traps (the C# four-members-for-three-combinations trap and the Python `YES`/`NO` trap) are one trap here. The override, forwarding and shared-body traps come from the Python draft and apply to C# unchanged; the override trap gains "implements an interface" for C#. The named-arguments and enum-validation traps are C#-only and say so. The C# draft's mention that the guidelines say not to use `Enum.IsDefined` is kept, with the practical alternative added.

Nothing was dropped in substance. The done checks are the C# draft's, with the Python draft's "by position" and "or a keyword" folded in.

Decision, 2026-12-02. The Python half stays. Its only backing is ruff's documentation for the off-by-default `FBT` rules, not a style guide, and the Sources section above says so, so the judge and reviewers can weigh it as such. The kind is `idiom`, decided on 2026-12-02: in `lib/crossroads/config.py` the kind is only a required label and no code branches on it, while the scoping by language is done by `languages`, so a language-neutral entry is an idiom whose `languages` list has more than one language.

Open question. TypeScript has the same smell and the Google TypeScript Style Guide's Comments section is reported to show a `/* shouldRender= */ true` parameter-name comment, which is the guide treating bare booleans at call sites as a readability problem; that sentence was not verified on 2026-12-02 and TypeScript is not listed here. If TypeScript is added later, its steps would use a string-literal union or an options object, which overlaps `options-parameter`, so the boundary between the two entries would need stating.
