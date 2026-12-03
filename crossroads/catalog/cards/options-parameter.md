# Options parameter

<!-- Scope: catalog.toml offers this entry for TypeScript (and JavaScript) units only, since the TypeScript batch of 2026-12-03. The Go lines are kept on purpose for when the Go batch lands; on a TypeScript or JavaScript unit, follow the general and TypeScript parts. -->

**Fits when** a function takes several parameters that only tune its behaviour and have no natural order, so callers pass `undefined`, `nil`, zero or `false` to skip the ones they do not care about, and call sites read as a row of unlabelled literals.

**Steps**
1. Split the parameters into the inputs every caller must give, which stay positional in their natural order, and the knobs that tune behaviour, which move. In Go, `ctx` stays first.
2. Gather the knobs in the language's form. In TypeScript, declare an interface with every field optional and take it as one destructured parameter, one level deep, with each default on the left: `{retries = 3, signal}: FetchOptions = {}`. In a JavaScript file, which has no interfaces, declare the options as a JSDoc `@typedef` with optional properties instead, and destructure the same way. In Go, use an options struct as the last parameter when most callers set some options or several functions share them, and variadic options (`...Option`, each an exported function returning a closure over an unexported options struct) when most callers set none, or an option needs arguments or can fail.
3. State each default once: in the destructuring in TypeScript and JavaScript, and in Go as the zero value of the field, so a caller who leaves it out gets the behaviour they had before.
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
