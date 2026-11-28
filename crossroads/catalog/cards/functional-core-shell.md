# Functional core, imperative shell

**Fits when** the unit both decides (branches on data) and performs I/O (clock, random, files, HTTP, database), so the decisions cannot be tested without the I/O.

**Steps**
1. Mark every line that reads from or writes to the outside world. What remains is the decision.
2. Extract the decision into a pure function: everything it needs comes in as arguments, including the current time; what should happen comes out as a value.
3. Reduce the original unit to a shell: read inputs, call the pure function, carry out what it returned.
4. Test the pure function with plain values. Leave the shell with at most one thin integration test.

**Traps**
- Do not pass a repository or client into the "pure" function. If it needs data, the shell fetches it first.
- When the decision needs data that depends on an earlier decision, split it into two pure steps with the shell between them.
- Do not move logging decisions out with the I/O. What to log is part of the returned value; writing it is the shell's job.

**Done when**
- The decision function has no imports from I/O libraries and no awaits.
- The shell has no branching beyond dispatching on the returned value.
