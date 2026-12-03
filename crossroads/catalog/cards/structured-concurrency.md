# Structured concurrency

**Fits when** the unit starts concurrent work that nothing awaits, cancels or collects errors from, or blocks on asynchronous work.

**Steps**
1. For each piece of started work, name its owner: the scope that must not finish before the work does.
2. Start the work inside that scope with the language's construct: `asyncio.TaskGroup` in Python, `Promise.all` or `allSettled` with an `AbortSignal` in TypeScript, `Task.WhenAll` with a `CancellationToken` in C#, `errgroup.WithContext` in Go, or a `sync.WaitGroup` with a `context.Context` passed down.
3. Pass cancellation down from the owner to everything it starts. Add a timeout where the caller cannot wait forever.
4. Remove blocking waits on asynchronous work (`.Wait()`, `.Result`, `run_until_complete` in a running loop) by making the caller asynchronous. In Go, `WaitGroup.Wait()` and `errgroup.Group.Wait()` are how the owner waits for its goroutines; they are the fix, not a blocking wait to remove.

**Traps**
- Work that must outlive the request is a job, not a task. Hand it to a queue or a hosted service, do not fire and forget.
- `async void` and an un-awaited promise lose their errors. Return the task and await it. In Go, a bare `go` statement loses them the same way: start it in the owner's group.
- Do not add parallelism the code did not have. This card is about ownership of work that is already concurrent.

**Done when**
- Every task started in the unit is awaited or cancelled before its owner returns.
- An error in any task reaches the owner.
