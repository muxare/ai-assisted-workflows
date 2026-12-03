# TypeScript idiom candidates for the crossroads catalog (plan item 10)

Reading pass done on 2026-12-02 against the live Google TypeScript Style Guide (https://google.github.io/styleguide/tsguide.html, fetched the same day) and against the rule lists of typescript-eslint's `strict-type-checked` and `stylistic-type-checked` configs and ESLint's `recommended` config, read from their sources on GitHub `main` the same day. A rule was kept only if no rule in those three sets flags it, if applying it changes the shape of a function, class or component and takes judgment, and if none of the nine existing entries already covers it. Where an opt-in lint rule exists that is not in those sets, it is named so the reviewer can weigh it.

On 2026-12-02 every anchored link in this file (4 full URLs and 46 short `#id` references, 50 in all) was checked against the ids on the live guide and all resolved, so 0 were corrected.

Four rules survive. All four come with a new smell rather than reusing an existing one, because none of the fourteen current cues describes them. Each proposed entry has `kind = "idiom"` and `languages = ["typescript"]` (see open question 1 about JavaScript).

Two of these landed in the live catalog on 2026-12-03, in the first TypeScript batch of item 10: `owned-listeners` (section 1.1) and `constructor-local-state` (section 1.4), with their smells, weights and cards as drafted here. Their live cards are `catalog/cards/owned-listeners.md` and `catalog/cards/constructor-local-state.md`, and those files, not the drafts below, are now the ones to change. `focused-try` and `options-object` landed in their merged, language-neutral forms, whose drafts are `cards/focused-try.md` and `cards/options-parameter.md`. Open question 1 was settled by treating JavaScript units as TypeScript for scoping, and open question 2 by a TypeScript trap in the live `railway-workflow` card.

Two of the four (the constructor-state one and, in its original wording, the listener one) are about classes. Most live runs are on React function components in relai-board, where classes are rare, so the listener card is written to cover `useEffect` as well; the constructor-state entry will fire mainly on services and stores.

## 1. Candidates

### 1.1 `owned-listeners`: Stable handler with teardown

**Source.** Google TS Style Guide, Functions, "Event handlers" (https://google.github.io/styleguide/tsguide.html#event-handlers), with "Arrow functions as properties" (#arrow-functions-as-properties) and "Rebinding this" (#rebinding-this). The guide says a handler that must be uninstalled needs a stable reference, and that `bind` must not be used in the expression that installs a handler, because it creates a reference that cannot be removed.

**Why it passes the filter.** No rule in the three sets checks that an installed listener is removed. `@typescript-eslint/unbound-method` (strict) flags passing `this.listener` unbound, but it is satisfied by `.bind(this)` or an inline arrow, which are exactly the forms that leak. `react-hooks/exhaustive-deps` checks dependencies, not cleanup. The fix changes the shape of the unit (a stable reference, a teardown path, often an `AbortController`), and it takes judgment to decide who owns the subscription and when it ends. `structured-concurrency` is about started work (tasks, promises, timers); `setTimeout` is already in its cue and stays there. Listeners and subscriptions are a separate kind of ownership that no entry covers.

```toml
[smells.listener_without_teardown]
cue = "addEventListener, subscribe or on(...) installed with an inline arrow or a .bind(...) call, with no matching remove that uses the same reference"
points_to = ["owned-listeners"]
weight = 3
languages = ["typescript"]

[entries.owned-listeners]
kind = "idiom"
languages = ["typescript"]
title = "Stable handler with teardown"
summary = "A listener is installed and never removed; give it a stable reference and remove it where its owner ends."
```

Draft card, `catalog/cards/owned-listeners.md`:

```markdown
# Stable handler with teardown

**Fits when** the unit installs an event listener or a subscription (`addEventListener`, `subscribe`, `on`, an observer) whose source lives longer than the unit's owner, and nothing removes it, or the removal passes a different reference from the one installed.

**Steps**
1. For each installed handler, name its owner: the component, class instance or scope whose end must also end the subscription. If the source is the owner itself, it needs no teardown; leave it.
2. Give the handler one stable reference. In a class, an arrow-function property (`private onResize = () => {…}`) or a field holding the unsubscribe function. In a React component, install it inside `useEffect` and keep the reference in that effect's closure.
3. Prefer an `AbortController` when several handlers share one owner: pass `{signal}` to every `addEventListener` and call `abort()` once at teardown.
4. Remove at the owner's end, in one place: the effect's cleanup function, `ngOnDestroy`, `disconnectedCallback`, or a `dispose()` the caller already calls.

**Traps**
- `this.handler.bind(this)` in both `add` and `remove` creates two different functions; the remove does nothing.
- Do not turn every method into an arrow property. Only handlers that must be removed need a stable reference; other callbacks are called through an inline arrow.
- A React effect that installs a handler built from props or state must list them as dependencies, so the old handler is removed before the new one is installed.
- Timers belong to structured concurrency, not here.

**Done when**
- Every installed handler whose source outlives its owner is removed when the owner ends, with the same reference it was installed with.
- No `.bind(...)` appears in an install or remove expression.
```

### 1.2 `focused-try`: Focused try blocks

**Source.** Google TS Style Guide, Control structures, "Keep try blocks focused" (https://google.github.io/styleguide/tsguide.html#keep-try-blocks-focused), with "Exception handling" (#exception-handling: catch assumes `Error`, do not defensively handle non-Errors, chain with `cause`) and "Function length" (#function-length: "it has to handle different types of exceptions in different places").

**Why it passes the filter.** No rule measures how much of a `try` block can actually throw. `no-useless-catch` and `no-empty` (ESLint recommended) only catch rethrow-only and empty catches; `preserve-caught-error` (recommended) only checks that a rethrow keeps the cause. Narrowing a try means deciding which calls the catch is really for, introducing a result variable or splitting the handler, so it takes judgment and changes the function's shape. `railway-workflow` covers a sequence of early exits interleaved with work; a single wide try is a different shape, and this entry keeps exceptions rather than replacing them with a result type (which is what the Google guide prefers; see open question 2).

```toml
[smells.wide_try]
cue = "a try block of 5 or more statements in which only 1 or 2 calls can throw what the catch handles"
points_to = ["focused-try"]
weight = 2
languages = ["typescript"]

[entries.focused-try]
kind = "idiom"
languages = ["typescript"]
title = "Focused try blocks"
summary = "A try wraps far more than can throw; shrink it to the calls the catch is for, so the reader sees what fails and how."
```

Draft card, `catalog/cards/focused-try.md`:

```markdown
# Focused try blocks

**Fits when** a `try` block wraps many statements, only a few of which can throw what its `catch` handles, so the reader cannot tell which call the handler is for, or one catch handles failures from unrelated calls.

**Steps**
1. List the calls inside the try that can throw, and for each, what the catch does with its failure.
2. Move every statement that cannot throw out of the try: before it if it prepares input, after it if it uses the result. Carry the result out in a `const` assigned from a small helper, or a `let` declared just before the try.
3. If two calls need different handling, give each its own try, or move each into a helper that handles its own failure.
4. In each catch, treat the value as an `Error` (an `assertIsError` helper, or `instanceof Error`), and when rethrowing wrap it as `new Error('…', {cause: e})`.

**Traps**
- Do not split a try inside a loop into one try per iteration if it costs readability or speed; the guide allows one try around the whole loop.
- Do not add `typeof e === 'string'` branches unless a named API is known to throw non-Errors; say which one in a comment.
- A catch that turns the failure into a return value in several places is a railway shape, not this one.
- Leave a short try alone when a temporary variable would make it harder to read.

**Done when**
- Every statement left inside a try can throw something its catch handles.
- Each catch handles failures from one kind of call, and rethrows keep the original as `cause`.
```

### 1.3 `options-object`: Options object parameter

**Source.** Google TS Style Guide, Functions, "Parameter initializers" (https://google.github.io/styleguide/tsguide.html#parameter-initializers): "Use default parameters sparingly. Prefer destructuring to create readable APIs when there are more than a small handful of optional parameters that do not have a natural order", and initializers must not have side effects or expose shared mutable state. The shape of the destructured parameter comes from Language features, "Object destructuring" (#object-destructuring): one level, defaults on the left-hand side, and `= {}` when the whole object is optional.

**Why it passes the filter.** None of the three sets limits optional or defaulted positional parameters. Core `max-params` and `default-param-last` exist but are not in ESLint recommended, and neither suggests the fix. `@typescript-eslint/no-useless-default-assignment` (strict) only removes defaults that can never apply. Turning positional optionals into an options object changes the signature and every call site, and choosing which parameters stay positional (the required ones with a natural order) is a judgment. No existing entry touches signatures. It applies to hooks and utilities in React code as much as to classes.

```toml
[smells.positional_optionals]
cue = "3 or more optional or defaulted positional parameters, or a call site that passes undefined or null only to reach a later one"
points_to = ["options-object"]
weight = 2
languages = ["typescript"]

[entries.options-object]
kind = "idiom"
languages = ["typescript"]
title = "Options object parameter"
summary = "Optional parameters with no natural order are passed by position; take them as one destructured options object with defaults."
```

Draft card, `catalog/cards/options-object.md`:

```markdown
# Options object parameter

**Fits when** a function or method takes several optional or defaulted parameters that have no natural order, so callers pass `undefined` to skip some, or call sites read as a row of unlabelled literals.

**Steps**
1. Split the parameters into the required ones with a natural order, which stay positional, and the optional ones, which move into an options object.
2. Declare an interface for the options, with each field optional and a short JSDoc comment where the name does not say enough.
3. Take the options as one destructured parameter, one level deep, with each default on the left-hand side: `{retries = 3, signal}: FetchOptions = {}`.
4. Update every call site to pass named fields, and drop the `undefined` placeholders.

**Traps**
- Defaults must have no side effects and must not share mutable state between calls (no `= this.defaultPaths`, no `= counter++`). Create a fresh value inside the default.
- Do not nest destructuring or use computed keys in the parameter. Destructure deeper inside the body.
- Do not move required parameters into the object just to make the signature uniform.
- Two optional parameters with a clear order are fine as they are.

**Done when**
- No call site passes `undefined` or `null` only to reach a later argument.
- Every optional input is a named, documented field with its default stated once in the signature.
```

### 1.4 `constructor-local-state`: Constructor-local state

**Source.** Google TS Style Guide, Classes, "Don't create member variables only used in constructors" (https://google.github.io/styleguide/tsguide.html#dont-create-member-variables-only-used-in-constructors), with "Class members" (#class-members: field initializers, "Use readonly", and the warning that a field initializer must not read a parameter property) and "Constructors" (#constructors).

**Why it passes the filter.** No rule in the three sets notices that a member is only used while constructing. `no-unused-private-class-members` (ESLint recommended) only fires on members never used at all, and only for `#private`. `@typescript-eslint/prefer-readonly` is opt-in and does not move anything. `@typescript-eslint/no-useless-constructor` (strict) only removes empty or pass-through constructors. The fix shrinks the class: parameter properties become plain parameters, fields become locals, and private methods that only fill constructor state become local functions, which takes judgment about what later methods really read. `ddd-aggregate` is about rules that live in callers, not about state the class keeps without needing it.

```toml
[smells.constructor_only_state]
cue = "a field, parameter property or private method read or written only during construction"
points_to = ["constructor-local-state"]
weight = 2
languages = ["typescript"]

[entries.constructor-local-state]
kind = "idiom"
languages = ["typescript"]
title = "Constructor-local state"
summary = "The class keeps members it only needs while it is built; make them constructor locals so the instance holds only what its methods read."
```

Draft card, `catalog/cards/constructor-local-state.md`:

```markdown
# Constructor-local state

**Fits when** a class keeps fields, parameter properties or private helper methods that only the constructor uses, so the instance carries state and dependencies that none of its methods read after construction.

**Steps**
1. For each member, list where it is read and written. Mark those that are touched only by the constructor or by methods that only the constructor calls.
2. Turn each marked parameter property (`private readonly serviceA: ServiceA`) into a plain constructor parameter.
3. Turn each marked field into a `const` inside the constructor, and each marked helper method into a local or module-level function that takes its inputs as parameters and returns its result.
4. Initialize the remaining fields where they are declared when they do not depend on constructor parameters, mark fields never reassigned after construction `readonly`, and drop the constructor if nothing is left in it.

**Traps**
- A field read from a template, a decorator or a subclass is not constructor-only. Search beyond the class before removing it.
- A field initializer must not read a parameter property (`= init(this.state)`); assign it in the constructor from the plain parameter instead.
- Do not move work out of the constructor into a lazy getter to save a field; that changes when the work happens.
- An instance that needs a dependency later must keep it. This card removes only what is unused after construction.

**Done when**
- Every field and parameter property is read by at least one method other than the constructor.
- No private method exists only to set state during construction.
```

## 2. Rejected, with reason

| Rule | Source section | Filter that killed it |
|---|---|---|
| Container classes with only static members | #container-classes | lint: `@typescript-eslint/no-extraneous-class` (strict, `allowStaticOnly: false`) |
| Private methods that do not use `this` → module-local functions; private properties into a separate non-exported class | #static-methods, #visibility | lint (opt-in): core `class-methods-use-this` flags it reliably; the fix is a mechanical lift, and the guide words it as "consider" |
| No `this` in static methods; no dynamic dispatch of statics | #static-methods | rare in TS/React code; local edit (criterion 2) |
| Getters must be pure; no pass-through accessors | #class-members | rare; converting to a method or public field is a local edit (criterion 2) |
| Do not use `#private`; use `readonly`; parameter properties; field initializers | #class-members | style or local edits; the useful part is folded into `constructor-local-state` |
| Return-type-only generics | #return-type-only-generics | lint: `@typescript-eslint/no-unnecessary-type-parameters` (strict) |
| Type and non-null assertions → runtime checks | #type-and-non-nullability-assertions | lint: `@typescript-eslint/no-non-null-assertion` (strict) for `!`; `as` on outside data is `boundary-parsing`; the rest is a one-line narrowing (criterion 2). `no-unsafe-type-assertion` exists but is opt-in |
| Object literal `as Foo` → annotation | #type-and-non-nullability-assertions | one-line edit (criterion 2); `consistent-type-assertions` can enforce it with `objectLiteralTypeAssertions: 'never'` |
| No `\|null`/`\|undefined` in type aliases; handle null close to where it arises | #nullableundefined-type-aliases | type-level edit; the behavioural half (null re-checked deep in logic) is `boundary-parsing` via `repeated_guards`, whose card names nullables |
| Simplest type construct over mapped and conditional types | #mapped-and-conditional-types | changes type declarations, not a function or class (criterion 2); see open question 3 |
| Prefer interfaces over type literal aliases | #prefer-interfaces-over-type-literal-aliases | lint: `@typescript-eslint/consistent-type-definitions` (stylistic) |
| Index signatures → `Map`/`Set` | #indexable-types--index-signatures-key-string-t | building the dict by hand is `collection-pipeline` (`x[k] +=` in its cue); in React state, plain objects are preferred to Maps; `delete obj[k]` is `no-dynamic-delete` (strict) |
| Tuple vs named fields; annotate structural types at declaration | #tuple-types, #use-structural-types | local edits (criterion 2) |
| `{}` type, wrapper types, `any`, `unknown` over `any` | #-type, #wrapper-types, #any-type | lint: `no-empty-object-type`, `no-wrapper-object-types`, `no-explicit-any`, `no-unsafe-*` (strict); `any` params picked apart are `boundary-parsing` |
| Prefer throwing over returning `{error}` objects | #exception-handling | not a smell to fix; contradicts `railway-workflow` (open question 2) |
| Only throw `Error`; `Promise.reject` with `Error` | #exception-handling | lint: `@typescript-eslint/only-throw-error`, `prefer-promise-reject-errors` (strict) |
| Empty catch blocks need a comment | #exception-handling | lint: `no-empty` (ESLint recommended) |
| `cause` must be an Error; keep cause on rethrow | #exception-handling | lint: `preserve-caught-error` (ESLint recommended); folded into `focused-try` |
| Defensive `catch` branches for non-Errors | #exception-handling | folded into `focused-try` as a step and a trap; too small for its own entry |
| Number coercion: no unary `+` or `parseFloat`, check NaN, "parsing at the wrong layer" | #type-coercion | local edit; the layer part is `boundary-parsing` |
| Enum values must not be coerced to boolean | #type-coercion | one-line comparison (criterion 2); `strict-boolean-expressions` is opt-in |
| `for…in` on objects and arrays | #iterating-objects, #control-flow-statements-and-blocks | lint: `@typescript-eslint/no-for-in-array` (strict); `guard-for-in` opt-in; local edit |
| `switch` must have a `default` | #switch-statements | local edit; status switches are `state-machine`, value switches `decision-table`; `switch-exhaustiveness-check` is opt-in |
| Assignment inside control conditions | #control-flow-statements-and-blocks | lint: `no-cond-assign` (ESLint recommended) |
| Concise arrow body leaking a return value | #arrow-function-bodies | lint: `@typescript-eslint/no-confusing-void-expression` (strict) |
| Pass arrow wrappers instead of named callbacks (`.map(parseInt)`) | #prefer-passing-arrow-functions-as-callbacks | local edit (criterion 2); `unicorn/no-array-callback-reference` exists outside the sets |
| Function declarations for named functions; no function expressions | #prefer-function-declarations-for-named-functions, #do-not-use-function-expressions | formatting/style; `func-style`, `prefer-arrow-callback` |
| Rest instead of `arguments`; spread instead of `apply` | #prefer-rest-and-spread-when-appropriate | lint: `prefer-rest-params`, `prefer-spread` (core) |
| Function length about 40 lines | #function-length | existing smell `long_function` (no entry, by design) |
| Mutable exports (`export let`) | #mutable-exports | module scope, not a unit; `import/no-mutable-exports` |
| Do not define new decorators | #decorators | rare outside Angular; framework policy, not a unit refactoring |
| Modules not namespaces; no `const enum`; no `with`, `eval`, prototype edits | #use-modules-not-namespaces, #disallowed-features | lint: `no-namespace` (strict), `no-with`, `no-implied-eval` (strict); not unit-shaped |
| Imports, naming, comments, JSDoc, array type syntax, `===` | various | formatting, naming, imports or comments; `array-type`, `eqeqeq` |

## 3. Open questions for the reviewer

1. **JavaScript files.** `lib/crossroads/ground.py` maps `.js`/`.jsx` to `javascript`, while `facts.py` maps them to `typescript`. Three of the four entries (`owned-listeners`, `focused-try`, `options-object`) apply unchanged to JavaScript. Should their `languages` be `["typescript", "javascript"]`, or should grounding treat JS as TS for the catalog?
2. **The Google guide against `railway-workflow`.** Exception handling says to prefer throwing over "returning an object with an error property". That is the shape `railway-workflow` proposes for TypeScript. It is not a candidate here, but it means a TypeScript reviewer following Google style may judge the railway proposal off-idiom. Worth a line in the railway card's traps for TypeScript, or a note in item 10's check step.
3. **Type-level idioms.** "Use the simplest type construct" (mapped and conditional types) is the only judgment-heavy rule left that does not pass criterion 2, because it changes declarations rather than code. If the catalog should also take units that are types (a type alias built from nested `Pick`/`Omit`/conditional operators), it would be the fifth candidate.
4. **Smells with an idiom-only target.** All four smells point only at their idiom entry, so a TypeScript-only smell reported on a Python unit becomes `other:` under the planned grounding rule. That matches item 10, but the smell cues are listed in the always-on `open_case` description, so four new cues cost description size for every language. Item 10 already plans to remeasure it.
