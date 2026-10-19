Represent the lifecycle explicitly: a closed set of states, a closed set of events/commands, and one transition function.

- Write `transition(state, event) -> new state (+ effects)` as a pure function. All transitions live there; no status checks scattered in `if`s elsewhere.
- Each state carries only the data valid in that state (a shipped order has a tracking number; a pending one does not). No nullable fields that are "only set in some states".
- Invalid transitions return a typed error, never silently ignore the event.
- Persist state via the shell; the transition function never does I/O.
- Add a test per allowed transition and one per rejected transition.
