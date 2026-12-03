# Railway-oriented workflow

**Fits when** the unit is a sequence of steps, each of which can fail, and the failure checks are interleaved with the work so the main path is hard to see.

**Steps**
1. List the steps in order and, for each, the ways it can fail. Give the failures one closed type.
2. Make each step a function from its input to a result: success with a value, or failure with a reason. No step throws for an expected failure.
3. Chain the steps so a failure skips the rest. Use the language's idiom: early `return` on a result in Python, a `Result` union with a small `andThen` in TypeScript, `Result<T>` with `Bind` or pattern matching in C#.
4. Turn the result into an exception, a status code or a message in one place, at the caller's edge.

**Traps**
- Do not wrap unexpected errors (bugs, lost connections) in the failure type. Let them throw.
- Do not introduce a functional library for three steps. A small result type and early returns are enough.
- Keep side effects that must not run after a failure behind the step that can fail.
- In TypeScript, the Google style guide prefers throwing to returning an object with an error property. Keep the result type inside the workflow, convert it at the edge as in step 4, and say in the proposal that this departs from that guide, so a reviewer who follows it sees the choice was deliberate.

**Done when**
- The main path reads top to bottom as the list of steps.
- Every expected failure is a value of one type, converted to output in one place.
