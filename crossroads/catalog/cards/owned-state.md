# Owned state

<!-- Scope: catalog.toml offers this entry for TypeScript (and JavaScript) units only, since the TypeScript batch of 2026-12-03. The Python, Go and C# lines are kept on purpose for when those batches land; on a TypeScript unit, follow the general and TypeScript parts. -->

**Fits when** the unit reads or changes a mutable value that lives at module, package or static level (a cache, a registry, a lazily created client, a counter, settings changed at runtime), so its behaviour depends on what earlier calls, other modules or other tests did to that value.

**Steps**
1. List every function that reads or writes the shared value, and who sets it (`init`, `main`, a static constructor, a `setX` function, tests). Together they are the state's real interface.
2. Decide the owner. If those functions belong together, make them methods of a type that holds the state as instance fields and takes its dependencies in its constructor: a small class in Python, TypeScript and C#, a struct with a `New` function in Go. If only one caller needs the state, make it a parameter instead. In TypeScript a factory function that returns an object closing over the state is an owner too. In C# this means a non-static class, so a `static` class, `static` fields and a static `Instance` property all go.
3. Create the owner once, where the application is wired together (`main`, an app factory, the root of a React tree, the DI registration in `Program.cs`), and pass it to the code that needs it. In C# register it with the container (`AddSingleton` when one shared instance is right) and take it as a constructor parameter. In React pass it through props or a context provider created at the root.
4. Delete the shared variable. Keep a module-level default only where the language's guide allows it: in Python keep it `_private`, reach it through functions and say why in a comment; in Go keep it as a thin proxy over a default instance, as `http.Handle` does over `http.DefaultServeMux`, and only in binaries; in TypeScript never as `export let`.

**Traps**
- Replacing a global dict with a global singleton object changes nothing, and neither does a global service locator (in C#, a static `IServiceProvider` or `GetService` calls). The point is that the caller decides which instance is used.
- `readonly`, `const` and `final` stop rebinding, not mutation. A `static readonly Dictionary`, a module-level `const cache = new Map()` or a memoising decorator such as `functools.cache` is still shared state. Make it a field of the owner when tests or callers need their own copy.
- Constants are fine. A lookup table, a compiled regexp, a frozen set or a registry filled once at startup (Go's `image.RegisterFormat`) passes the litmus test. Leave it.
- One shared instance is still shared across threads and requests. In C# a singleton that holds mutable state needs its own synchronization, and it must not capture a scoped service. In server-rendered TypeScript, module state is shared between requests.
- Do not thread the state through ten layers of calls. If that is what it takes, the owner belongs higher up, closer to where the callers already meet.

**Done when**
- The unit reads and writes no mutable module-level, package-level or static variable.
- A test can create two independent instances of the owner and exercise the unit with each, in parallel, without resetting anything between them.
