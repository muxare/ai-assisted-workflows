# Go idiom candidates for the crossroads catalog (plan item 10)

Reading pass done on 2026-12-02 against the live pages of Effective Go (https://go.dev/doc/effective_go), Go Code Review Comments (https://go.dev/wiki/CodeReviewComments), the Google Go Style Guide decisions (https://google.github.io/styleguide/go/decisions) and best practices (https://google.github.io/styleguide/go/best-practices), the staticcheck check list (https://staticcheck.dev/docs/checks/) and the go vet analyzer list (https://pkg.go.dev/cmd/vet).

On 2026-12-02 every anchored link in this file (76 as first written, plus three added in candidate B) was checked against the ids on the live pages and all resolved, so 0 anchors were corrected, though one cited section name that does not exist ("Returning interfaces") was replaced in candidate B.

Five candidates survive the filter. Two of them (D and E) are about errors, which is where Go's guides say the most that is structural and that no linter catches. One existing smell (`interleaved_error_checks`) and two existing cards (`railway-workflow`, `structured-concurrency`) fit Go badly as written; section 3 explains why.

---

## 1. Candidates

### A. Option struct or functional options

- **Smell** `long_parameter_list` (new)
  - `cue = "a function with 5 or more parameters, or 2 or more adjacent parameters of the same basic type (bool, int, string), that callers often pass as zero values"`
  - `weight = 2`
- **Entry** `go-option-struct`, kind `idiom`, languages `["go"]`
  - title: "Option struct or functional options"
  - summary: "A signature has grown a row of positional knobs; bundle them into an options struct, or variadic options when most callers set none."
- **Source**: Google Go Style Guide, best practices, "Function argument lists": https://google.github.io/styleguide/go/best-practices#option-structure and #variadic-options.
- **Filter**: no gofmt, vet or staticcheck check. revive's `argument-limit` (off by default, not in the listed set) counts parameters, but it does not decide between a struct, variadic options or splitting the function, which is the judgment the card carries. Not covered by any of the nine entries.

```markdown
# Option struct or functional options

**Fits when** a Go function takes a long row of positional parameters, several of the same type, and most call sites pass zero values or `false` for the ones they do not care about.

**Steps**
1. Separate the parameters every caller must give (the required inputs, and `ctx` first) from the knobs that tune behavior. Only the knobs move.
2. Choose the form. Use an options struct passed as the last parameter when most callers set some options, or options are shared by several functions. Use variadic options (`...Option`, each an exported function returning a closure over an unexported options struct) when most callers set none, options are rare, or an option needs arguments or can fail.
3. Make the zero value of every option mean the default, so a caller who leaves a field out gets the behavior they had before.
4. Change the call sites to name what they set. Delete the call sites' padding of zeros and `false`.

**Traps**
- Never put `context.Context` in the options struct. It stays the first parameter.
- Variadic options cost a type and a function per option. For three internal callers, an options struct is enough.
- A binary variadic option takes a value (`FailFast(enable bool)`), it is not switched on by being present. Options apply in order and the last one wins.
- Many knobs that only some callers use can mean the function does several things. Splitting it may be the better change.

**Done when**
- The signature has the required inputs and at most one options parameter.
- No call site passes a positional zero, `nil` or `false` just to reach a later argument.
```

### B. Consumer-owned interface, concrete return

- **Smell** `producer_side_interface` (new)
  - `cue = "an exported interface declared in the same package as its only implementation, with a New function that returns the interface, or an interface of 5 or more methods whose consumer calls 2 or fewer"`
  - `weight = 2`
- **Entry** `go-consumer-interface`, kind `idiom`, languages `["go"]`
  - title: "Consumer-owned interface, concrete return"
  - summary: "An interface lives beside its implementation for mocking; return the concrete type and let each consumer declare the few methods it uses."
- **Source**: Go Code Review Comments, "Interfaces": https://go.dev/wiki/CodeReviewComments#interfaces; Google decisions, "Interfaces": https://google.github.io/styleguide/go/decisions#interfaces; Google best practices, "Avoid unnecessary interfaces" (#avoid-unnecessary-interfaces), "Interface ownership and visibility" (#interface-ownership-and-visibility) and "Designing effective interfaces" (#designing-effective-interfaces, which holds the "accept interfaces, return concrete types" advice; the page has no section called "Returning interfaces"), all under https://google.github.io/styleguide/go/best-practices#interfaces.
- **Filter**: no gofmt, vet or staticcheck check (the `ireturn` and `interfacebloat` linters exist in golangci-lint, are off by default and are not in the listed set; neither moves the interface). Not covered: `ports-and-adapters` adds an interface where there is none, this entry moves or removes one that exists on the wrong side. The two agree on the end state (a small interface the logic owns), which is worth a line in the `ports-and-adapters` card for Go (section 3).

```markdown
# Consumer-owned interface, concrete return

**Fits when** a Go package exports an interface next to its only implementation, its constructor returns the interface, and consumers use a few of its many methods or use it only so tests can swap in a mock.

**Steps**
1. List each consumer of the interface and the methods it actually calls.
2. Change the constructor to return the concrete type (usually a pointer). Keep the type's methods as they are.
3. In each consumer package that needs a substitute, declare a small unexported interface with only the methods that consumer calls, and accept it as a parameter or struct field.
4. Delete the producer's interface if nothing else needs it, and the mocks generated for it. Test consumers with a hand-written fake of their small interface.

**Traps**
- Keep a producer-side interface when it is the product (`io.Writer`, generated RPC interfaces), when it hides methods that would let a caller break invariants, when the constructor chooses between implementations at runtime, or when it breaks an import cycle.
- Effective Go's case of a type that exists only to implement a standard interface (`crc32.NewIEEE` returning `hash.Hash32`) is the exception, not the default.
- Do not add a consumer interface for a dependency nobody substitutes. Taking the concrete type is fine.

**Done when**
- The constructor returns a concrete type, unless one of the exceptions above is named.
- Every interface a consumer accepts lists only methods that consumer calls, and is declared in the consumer's package.
```

### C. Instance values instead of package state

- **Smell** `package_state` (new)
  - `cue = "a function that reads or writes a package-level var holding a client, connection, map, registry, cache or mutable config, or relies on init() to set it"`
  - `weight = 3`
- **Entry** `go-instance-state`, kind `idiom`, languages `["go"]`
  - title: "Instance values instead of package state"
  - summary: "Behavior depends on package-level variables; move the state into a type the caller constructs and pass dependencies in explicitly."
- **Source**: Google best practices, "Global state", with "Major forms of package state APIs" (https://google.github.io/styleguide/go/best-practices#globals-forms), "Litmus tests" (#globals-litmus-tests) and "Providing a default instance".
- **Filter**: no vet or staticcheck check (`gochecknoglobals` and `gochecknoinits` exist in golangci-lint, off by default, and flag every global including constant-like ones, so they neither flag this reliably nor fix it). Not covered by `ports-and-adapters` (which is about vendor types leaking into logic, not about where the dependency lives) or `functional-core-shell`. The Python and TypeScript passes may find the same thing as a module-level singleton; if they do, this could become a language-neutral entry instead (open question 2).

```markdown
# Instance values instead of package state

**Fits when** a Go function's behavior depends on a package-level variable that holds a client, connection, registry, cache or settings, set at init or by an exported setter, so tests and callers interact through it.

**Steps**
1. List the package-level variables the unit reads or writes and who sets them (`init`, `main`, a `SetX` function, tests).
2. Define a type that holds them as fields, with a constructor that takes the dependencies as arguments. Move the functions that use the state onto that type as methods.
3. Construct the instance in `main` (or the test) and pass it to whoever calls the methods. Dependencies are passed in, not looked up.
4. If callers need a package-level convenience, keep it only as a thin proxy over a default instance (as `http.Handle` does over `http.DefaultServeMux`), and only for binaries, not libraries.

**Traps**
- State that is logically constant (a lookup table, a compiled regexp, a registry filled once like `image.RegisterFormat`) passes the litmus test. Leave it.
- Do not replace a global with a service locator that is itself global. That is the same smell.
- Tests that swap globals to inject fakes are the symptom. After the change, they build their own instance and can run in parallel.

**Done when**
- The unit reads no mutable package-level variable.
- Two instances with different dependencies can exist in one test without affecting each other.
```

### D. Return the failure, do not signal it in band or panic

- **Smells** (both new, both point to the same entry)
  - `in_band_error`: `cue = "a function that returns -1, \"\", nil or a zero value to mean failure, and callers that compare the result against it"`, `weight = 2`
  - `library_panic`: `cue = "panic, log.Fatal or os.Exit outside main and init on a condition a caller can cause (bad input, missing file, failed call), or a Must function called with runtime input"`, `weight = 3`
- **Entry** `go-error-return`, kind `idiom`, languages `["go"]`
  - title: "Return the failure as the last result"
  - summary: "Failure is a magic value or a panic; return it as a trailing error or ok bool, so the compiler makes callers face it."
- **Source**: Go Code Review Comments, "In-band errors" (https://go.dev/wiki/CodeReviewComments#in-band-errors) and "Don't panic" (#dont-panic); Google decisions, "In-band errors" (https://google.github.io/styleguide/go/decisions#in-band-errors), "Returning errors" (#returning-errors), "Don't panic" (#dont-panic) and "Must functions" (#must-functions); Google best practices, "Program checks and panics" (https://google.github.io/styleguide/go/best-practices#checks-and-panics) and "When to panic"; Effective Go, "Panic".
- **Filter**: ST1008 only checks that an existing error is the last result; nothing flags a sentinel return value or a panic on input. Changing the signature and every caller takes judgment. Not covered by `railway-workflow` (which assumes failures are already values) or `boundary-parsing`.

```markdown
# Return the failure as the last result

**Fits when** a Go function reports failure through its ordinary result (-1, an empty string, a nil pointer, a zero struct) or by panicking or exiting on a condition its caller can cause.

**Steps**
1. Name each way the function can fail and decide what the caller needs: only whether it worked (add `ok bool`, as a map lookup does) or why it failed (add `error`). The new result goes last.
2. Change the function to return the real value only on success, and the zero value with `false` or a non-nil error otherwise. Replace `panic` and `log.Fatal` on input or I/O with a returned error that says what went wrong.
3. Change each caller from comparing against the magic value, or from `recover`, to checking the new result, handling it or returning it wrapped.
4. If some callers really do want to stop on failure at startup or in tests, add a separate `MustX` that calls `X` and panics, and use it only there.

**Traps**
- Panicking stays right for programmer errors that indicate a bug (API misuse, an impossible state), and `log.Fatal` stays right in `main`.
- A panic used internally for deep unwinding is fine if it never leaves the package and is recovered into an error at the exported function.
- Do not return both a useful value and a non-nil error unless the doc says so; callers treat the other results as unspecified when `err != nil`.

**Done when**
- No result value doubles as a failure marker, and no caller compares against one.
- Nothing outside `main`, `init` and test setup panics or exits on a condition a caller can cause.
```

### E. Structured errors instead of matching text

- **Smell** `error_string_match` (new)
  - `cue = "a branch that decides on err.Error() or an error message through ==, strings.Contains, HasPrefix or a regexp"`
  - `weight = 3`
- **Entry** `go-structured-error`, kind `idiom`, languages `["go"]`
  - title: "Structured errors instead of matching text"
  - summary: "Callers branch on an error's message; give the producer a sentinel or error type and let callers use errors.Is or errors.As."
- **Source**: Google best practices, "Error structure" (https://google.github.io/styleguide/go/best-practices#error-structure) and "Adding information to errors" with the `%v`/`%w` choice (#error-extra-info); Effective Go, "Errors" (type assertion on `*os.PathError`).
- **Filter**: no vet or staticcheck check (SA1032 checks argument order of `errors.Is`, `errorsas` checks the `errors.As` target; neither finds string matching). `errorlint` in golangci-lint flags `==` on errors and type assertions, not text matching. Not covered by any of the nine entries. The smell is visible in the consumer unit; the fix reaches into the producer, which is why it takes judgment.

```markdown
# Structured errors instead of matching text

**Fits when** Go code decides what to do about an error by reading its message: comparing `err.Error()`, searching it with `strings.Contains` or a regexp.

**Steps**
1. List the distinct conditions the callers try to recognize and the place each error is created.
2. In the producer, give each condition a structure: an exported sentinel (`var ErrNotFound = errors.New(...)`) when the condition carries no data, or an exported error type with fields when the caller needs details (as `os.PathError` does).
3. Make every layer between producer and caller wrap with `%w`, not `%v`, so the structure survives. Use `%v` only where the chain is meant to stop, at a system boundary.
4. Change the callers to `errors.Is(err, ErrX)` or `errors.As(err, &target)`. Delete the string checks.

**Traps**
- The producer may be a third-party package that only exposes text. Then match in one adapter function next to the call, and give your own code a sentinel to check.
- Do not export a sentinel for every failure. Only conditions some caller must tell apart need structure.
- Wrapping with `%w` makes the wrapped error part of your API. At a package boundary where callers should not depend on it, translate instead.

**Done when**
- No code branches on an error message.
- Every condition a caller tells apart is a sentinel or type, checked with `errors.Is` or `errors.As`.
```

---

## 2. Rejected, with reason

| Rule | Source section | Killed by |
|---|---|---|
| Run gofmt; formatting, line length, import grouping | CRC #gofmt, #imports, #line-length | formatting (gofmt, goimports) |
| Naming: MixedCaps, initialisms, receiver names, package names, variable name length | CRC #mixed-caps, #initialisms, #receiver-names, #package-names, #variable-names; Google decisions naming | naming; ST1003, ST1006, ST1016 |
| Doc and package comments | CRC #comment-sentences, #doc-comments, #package-comments | comment style; ST1000, ST1020-ST1022 |
| Error strings lower case, no punctuation | CRC #error-strings; decisions #error-strings | ST1005 |
| Error is the last result | decisions #returning-errors | ST1008 (only the position; the in-band part survives as D) |
| Don't discard errors with `_` | CRC #handle-errors; decisions #handle-errors | errcheck in golangci-lint; vet `unusedresult` for listed functions; mechanical |
| Indent error flow, omit else after return | CRC #indent-error-flow; Effective Go "If" | mechanical; revive `indent-error-flow`/`superfluous-else`; S1023 covers redundant control flow. Also overlaps `deep_nesting` |
| Context first parameter, not stored in a struct | CRC #contexts; decisions #contexts | mechanical move; `containedctx` and revive `context-as-argument` in golangci-lint; SA1012 for nil ctx; vet `lostcancel` for cancel |
| Custom context types | decisions #custom-contexts | rare; not a function-shape judgment |
| Don't copy values with pointer methods (mutex, buffer) | CRC #copying; decisions #copying | vet `copylocks` |
| Pass values, not pointers to save bytes | CRC #pass-values | not a shape change with judgment; mostly signature micro-edits |
| Receiver type consistency | CRC #receiver-type | ST1016-adjacent; revive `receiver-naming`; small mechanical choice; SA4005 for lost writes |
| Goroutine lifetimes | CRC #goroutine-lifetimes; decisions #goroutine-lifetimes | covered by `structured-concurrency`; SA2000, SA2002, vet `testinggoroutine`, `waitgroup` cover parts |
| Synchronous functions (return results, not channels/callbacks) | CRC #synchronous-functions; decisions #synchronous-functions | borderline; mostly covered by `structured-concurrency` (open question 3) |
| Share memory by communicating | Effective Go "Share by communicating" | not a unit-level rule; Effective Go itself says a mutex is often fine |
| Named results and naked returns | CRC #named-result-parameters, #naked-returns; Effective Go | signature cosmetics; revive `bare-return`, nakedret in golangci-lint |
| Declaring empty slices as `var t []T` | CRC #declaring-empty-slices | formatting-level; gocritic; not shape |
| Size hints with `make` | best practices #vardeclsize | performance micro-edit; prealloc linter |
| Composite literal over `new` plus field sets | Effective Go "Constructors and composite literals"; best practices #vardeclcomposite | mechanical; QF1007/S1021-adjacent |
| Make the zero value useful | Effective Go "Allocation with new" | good design advice but rarely a decision about one unit; folded into A's step 3 and C |
| Generics only when needed, no DSLs | decisions #generics | a "don't" rather than a target shape; used as evidence in section 3 |
| Type aliases rare | decisions #type-aliases | not unit shape |
| crypto/rand for keys | CRC #crypto-rand; decisions #cryptorand | gosec G404; not shape |
| Must functions only at startup | decisions #must-functions | folded into D |
| Don't log and return the same error | best practices #error-logging | small deletion, not a shape change; could be a trap in D or E |
| Propagate init errors to main | best practices "Program initialization" | folded into D |
| Package size and util packages | best practices #package-size, "Util packages" | package level, outside crossroads' one-unit scope (belongs to the survey) |
| String concatenation with strings.Builder | best practices "String concatenation" | performance micro-edit; S1039, S1025 nearby; not shape |
| Flags only in main | decisions #flags | narrow; overlaps C (package state) |
| Test rules: useful failures, no assertion libraries, cmp.Diff, t.Error vs t.Fatal, t.Helper, table-driven tests | CRC #useful-test-failures; decisions #assert, #identify-the-function, #keep-going, #types-of-equality; best practices #t-fatal, #test-helper-error-handling, #t-fatal-goroutine | test-code style, not production unit shape; vet `testinggoroutine`, SA2002; table-driven tests are already the `decision-table` shape |
| Embedding instead of forwarding methods | Effective Go "Embedding" | judgment but rarely a smell in one unit; QF1008 covers the selector cleanup |
| `switch` without `break` | decisions #switch-and-break | formatting-level; S1023 |
| Interface compliance check `var _ I = (*T)(nil)` | Effective Go "The blank identifier" | one-line addition, not shape |
| `%q`, `any` over `interface{}` | decisions #use-q, #use-any | formatting/modernize; gopls `modernize` analyzer |

### Recheck against golangci-lint's defaults (2026-12-02)

A decision taken on 2026-12-02 says a rule counts as already covered by a linter only when the linter flags it at its default or common recommended setting. golangci-lint's default set (`linters.default: standard`, per https://golangci-lint.run/docs/linters/ and the configuration reference, checked 2026-12-02) is errcheck, govet, ineffassign, staticcheck and unused; revive, containedctx, nakedret, gocritic, prealloc, gosec, errorlint, gochecknoglobals and ireturn are all off by default. The rows above that leaned on an optional linter, rechecked on their other grounds:

- **Don't discard errors with `_`**: errcheck is on by default, but its `check-blank` setting defaults to false, so `x, _ := f()` is not flagged. The rejection still holds on the other filter: handling or returning one error is a local edit, not a shape change.
- **Indent error flow, omit else after return**: revive is off. Still holds: dropping an `else` after a `return` is mechanical, and the nesting part is the existing `deep_nesting` smell.
- **Context first parameter, not stored in a struct**: containedctx and revive are off. The first-parameter half still holds as a mechanical reorder. The not-stored-in-a-struct half does not clearly hold: taking a `context.Context` field out of a struct means threading `ctx` through every method that used it, which changes signatures and takes judgment about the context's lifetime, and no entry covers it (`structured-concurrency` would only mention passing ctx down). **Flagged: this half may now survive.**
- **Receiver type consistency**: revive `receiver-naming` was never the real killer (it checks names, not pointer versus value). Still holds as a small mechanical choice.
- **Named results and naked returns**: revive and nakedret are off. Still holds: signature cosmetics, not a shape change.
- **Declaring empty slices as `var t []T`**: gocritic is off. Still holds: a one-line declaration change.
- **Size hints with `make`**: prealloc is off. Still holds: a performance micro-edit, not a shape change.
- **crypto/rand for keys**: gosec is off. Still holds: swapping an import and call is not a shape change.

One related finding outside the optional linters: staticcheck's own default configuration, and golangci-lint's default for it, leave out ST1000, ST1003, ST1016 and ST1020 to ST1022 (and staticcheck also ST1023). The naming and doc-comment rows cite those checks, but they also fall under the naming and comment-style filters, so both rejections still hold.

---

## 3. Existing entries that misfit Go

**`railway-workflow` and the `interleaved_error_checks` smell.** In Go, three or more `if err != nil { return ... }` checks between steps of real work is not a smell, it is the idiom. Go Code Review Comments, "Handle Errors" (https://go.dev/wiki/CodeReviewComments#handle-errors) and "Indent Error Flow" (#indent-error-flow), and Google decisions "Handle errors" and "Indent error flow" (https://google.github.io/styleguide/go/decisions#handle-errors), prescribe exactly that shape: check each error, handle or return it, keep the happy path at the left margin. A `Result[T]` type with `AndThen` runs into Google decisions "Generics" (#generics), which says not to use generics to build DSLs or for premature abstraction. The cue as written ("3 or more early exits interleaved with 2 or more steps of real work", weight 3) will fire on most non-trivial Go functions, so Go cases will be steered towards a pattern the guides advise against, and the open track will usually propose "leave it" and win. My recommendation is that `interleaved_error_checks` is not offered for Go at all (the languages field on smells, from step 3 of item 10, would allow that), or, if kept, its Go step 3 says "extract the steps into functions returning `(T, error)` and keep early returns, wrapping with `%w`", which is very close to what the open track would say anyway. The only Go-native railway technique I know of, the sticky-error writer from the Go blog post "Errors are values" (https://go.dev/blog/errors-are-values), is outside the four guides named in the plan and fits only repeated calls on one object.

**`structured-concurrency` and the `unstructured_concurrency` smell.** The card's step 2 names constructs for Python, TypeScript and C# but none for Go, and its cue lists `.Wait()` as a smell, while in Go `sync.WaitGroup.Wait()` and `errgroup.Group.Wait()` are the fix. The cue also does not mention Go's actual tell, a bare `go func()` with no WaitGroup, errgroup, done channel or context. Go Code Review Comments "Goroutine Lifetimes" (https://go.dev/wiki/CodeReviewComments#goroutine-lifetimes) and "Contexts" (#contexts), and Google decisions "Goroutine lifetimes" and "Synchronous functions", support adding: cue text "`go` statement whose goroutine nothing waits for or cancels"; step 2 for Go: `errgroup.WithContext` (golang.org/x/sync) or `sync.WaitGroup` plus a `context.Context` passed down; and step 4 rewritten so it does not flag `Wait()` in Go.

**`collection-pipeline` and `manual_collection_loop`.** The cue ("a loop that builds a list, sum or map by hand with ... append") describes idiomatic Go. Go has no map/filter chain in the standard library apart from a few `slices` and `maps` helpers and range-over-func iterators, and Go Code Review Comments "Declaring Empty Slices" (https://go.dev/wiki/CodeReviewComments#declaring-empty-slices) shows `var t []string` followed by appends as the preferred form. Google decisions "Generics" argues against building a pipeline DSL. No guide says "avoid loops", so this is weaker evidence than the railway case, but the card's step 3 has no Go equivalent to name. I would either exclude the smell for Go or give the Go card a narrower step: replace the loop with a `slices`/`maps` function (`slices.IndexFunc`, `slices.DeleteFunc`, `slices.Collect(maps.Keys(m))`) only where one exists, and otherwise extract the loop into a named function.

**`ports-and-adapters`** fits Go, but its step 1 should say where the port lives in Go: in the consumer's package, unexported, with only the methods the logic calls (Go Code Review Comments "Interfaces"). Without that, a Go application of the card tends to produce the producer-side interface that candidate B exists to undo.

The other five (`state-machine`, `decision-table`, `boundary-parsing`, `functional-core-shell`, `ddd-aggregate`) read fine for Go. `raw_input_types` should list `map[string]any` and `interface{}` in its cue, which it nearly does already.

---

## 4. Open questions for the reviewer

1. **Which linters count.** The filter names gofmt, go vet and staticcheck. Several rules were rejected or kept depending on whether golangci-lint's optional linters (revive, errcheck, containedctx, errorlint, gochecknoglobals, ireturn) count as "common". I counted errcheck and revive's mechanical rules as killing a rule when the fix is mechanical, and did not let a count-only flag (revive `argument-limit`, `gochecknoglobals`) kill a rule whose fix takes judgment. Confirm this reading, or tell me to apply it the other way. Decided on 2026-12-02: only default or common recommended settings count; the recheck is under section 2.
2. **C may be language-neutral.** Package-level state behind a function is the same smell as a module-level singleton in Python or TypeScript. If the other language passes find it too, it should be a `structure` entry with language-specific steps rather than a Go idiom.
3. **Synchronous functions.** "Prefer synchronous functions" (CRC #synchronous-functions) is a real Go shape change: a function that starts a goroutine and returns a channel for one result becomes one that returns the result. I treated it as covered by `structured-concurrency`, but that card's trap says not to add parallelism, and this rule is about removing it. If the reviewer wants it, it would be a trap or step in a Go variant of `structured-concurrency` rather than a sixth entry.
4. **Two smells to one entry in D.** `in_band_error` and `library_panic` both point to `go-error-return`. If the catalog prefers one smell per idiom entry, keep `library_panic` (weight 3, more common in real code) and fold in-band errors into its card.
