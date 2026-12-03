# Collection pipeline

**Fits when** a loop walks a collection and filters, transforms, groups or totals it into a new value by hand.

**Steps**
1. Say what the loop produces in one sentence. Each clause of that sentence becomes a stage.
2. Split the loop body into stages in this order: select (filter), reshape (map), combine (group, sum, reduce).
3. Rewrite it as a chain using the language's own operations: comprehensions and `sum`/`groupby` in Python, `filter`/`map`/`reduce` in TypeScript, LINQ in C#. Go has no general pipeline: use a `slices` or `maps` helper where one does the whole job (`slices.IndexFunc`, `slices.DeleteFunc`, `slices.Collect(maps.Keys(m))`), and otherwise keep the loop and extract it into a named function that says what it produces.
4. Give a name to any stage whose condition or projection is longer than one short expression.

**Traps**
- A loop that performs side effects per item (sends, saves, logs decisions) is not a pipeline. Build the list of things to do with a pipeline, then run a plain loop over it.
- Do not chain so far that a reader has to track three shapes at once. Break the chain and name the intermediate value.
- Watch for early exit and running state across iterations: those need `takewhile`, `any`, `all` or a fold, or the loop should stay.

**Done when**
- No mutable accumulator is declared before the code and appended to inside it. In Go, one may remain inside the named function from step 3.
- Each stage can be read without reading the others.
