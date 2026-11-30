# Parse, don't validate

**Fits when** loose input (a dict, `any`, a raw string, a nullable) travels into the unit and is checked for shape or range there, often more than once.

**Steps**
1. Find where the loose value enters the code you own. That is the boundary.
2. Define a type whose values are always valid: required fields present, numbers in range, strings non-empty, variants as a closed set.
3. Write one parser at the boundary: loose input in, the valid type or a list of problems out.
4. Change the unit to accept the valid type. Delete every guard inside it that the type now guarantees.

**Traps**
- A validator that returns `true` and leaves the value loose does not count. The parser must return the new type.
- Do not parse in the middle of the logic. If the unit is not at the boundary, change its signature and parse in its caller.
- Do not model more than the unit uses. Parse the fields that are read.

**Done when**
- The unit's parameters cannot hold an invalid value.
- No guard inside the unit re-checks what the type states.
