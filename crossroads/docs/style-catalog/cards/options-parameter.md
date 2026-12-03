# Draft card: `options-parameter`

Merged on 2026-12-02 for plan item 10 from the TypeScript draft `options-object` (`style-catalog/typescript.md`, section 1.3) and the Go draft `go-option-struct` (`style-catalog/go.md`, candidate A). The card landed in the live catalog on 2026-12-03, in the first TypeScript batch of item 10: the live card is `catalog/cards/options-parameter.md`, and that file, not this draft, is now the one to change. The smell and the entry were landed with `languages = ["typescript"]` only, so the Go steps stay in the live card but are not offered until their languages' batches land; a comment under the card's title says so. One wording differs from the draft below: the live step 2 gives JavaScript its own sentence, naming a JSDoc `@typedef` with optional properties in place of the interface, rather than the draft's parenthesis, and step 3 names JavaScript beside TypeScript, because JavaScript units are scoped as TypeScript by item 10's code change.

## Header

```toml
[smells.positional_knobs]
cue = "3 or more parameters that only tune behaviour and have no natural order (optional, defaulted, or passed as a zero value by most callers), or a call site that passes undefined, null, nil, 0 or false only to reach a later argument"
points_to = ["options-parameter"]
weight = 2
languages = ["typescript", "go"]

[entries.options-parameter]
kind = "idiom"
languages = ["typescript", "go"]
title = "Options parameter"
summary = "Optional knobs with no natural order are passed by position; take them as one options object or struct, so call sites name what they set."
```

Sources per language:

| Language | Guide | Section | Link |
|---|---|---|---|
| TypeScript | Google TypeScript Style Guide | Functions, "Parameter initializers" | https://google.github.io/styleguide/tsguide.html#parameter-initializers |
| TypeScript | Google TypeScript Style Guide | Language features, "Object destructuring" | https://google.github.io/styleguide/tsguide.html#object-destructuring |
| Go | Google Go Style Guide, best practices | "Function argument lists", "Option structure" | https://google.github.io/styleguide/go/best-practices#option-structure |
| Go | Google Go Style Guide, best practices | "Function argument lists", "Variadic options" | https://google.github.io/styleguide/go/best-practices#variadic-options |

All four links were checked by the language passes on 2026-12-02 and were not fetched again for this merge.

## Card

```markdown
# Options parameter

**Fits when** a function takes several parameters that only tune its behaviour and have no natural order, so callers pass `undefined`, `nil`, zero or `false` to skip the ones they do not care about, and call sites read as a row of unlabelled literals.

**Steps**
1. Split the parameters into the inputs every caller must give, which stay positional in their natural order, and the knobs that tune behaviour, which move. In Go, `ctx` stays first.
2. Gather the knobs in the language's form. In TypeScript, declare an interface (a JSDoc typedef in JavaScript) with every field optional and take it as one destructured parameter, one level deep, with each default on the left: `{retries = 3, signal}: FetchOptions = {}`. In Go, use an options struct as the last parameter when most callers set some options or several functions share them, and variadic options (`...Option`, each an exported function returning a closure over an unexported options struct) when most callers set none, or an option needs arguments or can fail.
3. State each default once: in the destructuring in TypeScript, and in Go as the zero value of the field, so a caller who leaves it out gets the behaviour they had before.
4. Change every call site to name what it sets, and delete the placeholders that only padded the position of a later argument.

**Traps**
- Do not move required inputs into the options just to make the signature uniform. In Go, `context.Context` never goes in the options struct.
- In TypeScript, a default must have no side effects and must not share mutable state between calls (no `= this.defaultPaths`, no `= counter++`). Do not nest destructuring in the parameter; destructure deeper inside the body.
- In Go, variadic options cost a type and a function per option, and for a few internal callers a struct is enough. A boolean option takes a value (`FailFast(enable bool)`) rather than being switched on by its presence, and options apply in order with the last one winning.
- Two optional parameters with a clear order are fine as they are.
- Many knobs that only some callers use can mean the function does several things. Splitting it may be the better change.

**Done when**
- The signature has the required inputs and at most one options parameter.
- No call site passes a placeholder only to reach a later argument.
- Every knob is a named field whose default is stated in one place.
```

## Merge notes

The two drafts react to the same thing from different directions. The TypeScript cue counts optional or defaulted positional parameters, because TypeScript has optional parameters and the guide's rule is about "optional parameters that do not have a natural order". The Go cue counts all parameters (five or more) or adjacent parameters of the same basic type, because Go has no optional parameters, so a knob shows up only as a parameter that callers fill with a zero value. The merged cue keeps the TypeScript shape of the count, three or more parameters, but defines a knob by what it does rather than by its syntax: it tunes behaviour, has no natural order, and is optional, defaulted, or passed as a zero value by most callers. That definition lets one cue fire in both languages. The second half of the cue, a call site that passes a placeholder only to reach a later argument, comes from the TypeScript cue and is also the Go draft's "Done when" condition, so it was already shared in substance; the list of placeholders now covers both languages.

Two parts of the Go cue were dropped on purpose. "5 or more parameters" fires on long lists of required inputs, where the fix is a parameter object of required fields or splitting the function, and neither is what this card does; keeping it would make the smell a general long-parameter-list smell and pull in units the card does not fit. "2 or more adjacent parameters of the same basic type" is a call-site readability problem that applies to required parameters too (two adjacent `string` arguments that can be swapped), and its fix is often a named type rather than an options struct. Both are better left to the open track. The smell name follows the proposal in `crossroads-style-catalog.md`, `positional_knobs`, rather than either draft's name, because "knobs" is the Go draft's word for exactly the parameters the merged cue counts.

The card's steps follow the shared skeleton of both drafts: separate required inputs from knobs, gather the knobs, settle the defaults, fix the call sites. Step 1 is the TypeScript step 1 with the Go rule that `ctx` stays first. Step 2 is where the languages genuinely diverge, so it carries one sentence per language: the TypeScript one merges the draft's steps 2 and 3 (interface, one-level destructuring, defaults on the left), and the Go one is the Go draft's step 2 unchanged except for dropping "options are rare", which said the same as "most callers set none". Step 3 is new as a shared step: the TypeScript draft states defaults inside step 3's destructuring and the Go draft has a separate zero-value step, and putting both under "state each default once" gives the "Done when" line something to check. The JSDoc note from the TypeScript draft's step 2 ("a short JSDoc comment where the name does not say enough") was dropped as good practice that does not change the shape of the unit.

The traps are the union of both drafts, merged where they said the same thing. "Do not move required parameters into the object" (TypeScript) and "never put `context.Context` in the options struct" (Go) became one trap, since `ctx` is the Go case of a required input. The TypeScript traps on side-effect-free defaults and shallow destructuring were combined into one TypeScript-only trap, and the Go traps on the cost of variadic options and on boolean options taking a value were combined into one Go-only trap. "Two optional parameters with a clear order are fine" comes from TypeScript and "splitting may be the better change" from Go; both apply to either language.

The kind is `idiom`, decided on 2026-12-02: in `lib/crossroads/config.py` the kind is only a required label and no code branches on it, while the scoping by language is done by `languages`, so a language-neutral entry is an idiom whose `languages` list has more than one language. The title "Options parameter" is new; the drafts' titles named one language's form each.

Decisions, 2026-12-02. The threshold stays at three knobs. A knob is defined by what it does rather than by counting all parameters, and three unordered optional arguments already make call sites rows of unlabelled literals; the Go draft's five counted required parameters too, which this card does not fix. The number is provisional until it has been run on a real Go unit. On JavaScript, `crossroads-style-catalog.md` said this entry applies to JavaScript unchanged, which was not quite true, because step 2 declares an interface that JavaScript does not have. Step 2 now names the JSDoc typedef as the JavaScript form, so the card works for JavaScript if item 10 lets the catalog treat `javascript` as `typescript`.
