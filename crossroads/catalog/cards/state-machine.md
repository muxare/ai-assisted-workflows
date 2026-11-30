# Explicit state machine

**Fits when** the unit moves one thing through a small set of named states, and each branch both checks the current state and sets the next one.

**Steps**
1. List the states the code already uses, and the events that move between them. Name both as closed types (enum, union, sealed class).
2. Write the transition table in one place: (state, event) -> next state, or "not allowed".
3. Replace the scattered checks with one function: `next(state, event)`. An illegal pair fails in that function and nowhere else.
4. Move the side effects of a transition next to the table entry that triggers them, or return them as a value for the caller to run.

**Traps**
- A boolean pair such as `is_paid` and `is_shipped` is a hidden state set. Fold it into the state type, do not keep both.
- Do not add a state library or a class per state for fewer than about six states.
- Keep strings from storage or the wire out of the table: parse them into the state type at the edge.

**Done when**
- Every state and every allowed transition can be read from one table.
- No code outside `next` compares or assigns the state field.
