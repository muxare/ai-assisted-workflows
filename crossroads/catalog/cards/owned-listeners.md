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
