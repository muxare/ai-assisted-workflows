# Aggregate with invariants

**Fits when** a type exposes setters and the rules about its valid states are enforced by the code that writes to it.

**Steps**
1. List the rules callers apply before or after they set fields. Each rule is an invariant of the type.
2. For each change callers make, add a method on the type named after the business action. The method checks the invariant and makes the change.
3. Close the setters. Creation goes through a constructor or factory that returns only valid instances.
4. Change the callers to call the methods. Delete their copies of the rules.

**Traps**
- Do not pull services, repositories or HTTP into the type. An aggregate decides from its own data and its arguments.
- Do not grow the aggregate across a consistency boundary. Refer to other aggregates by identifier.
- If the type is a plain record with no rules, leave it. This card is for types that have invariants.

**Done when**
- No code outside the type assigns its fields.
- Each invariant is checked in exactly one method.
