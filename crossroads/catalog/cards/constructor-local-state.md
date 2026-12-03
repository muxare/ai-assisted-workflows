# Constructor-local state

**Fits when** a class keeps fields, parameter properties or private helper methods that only the constructor uses, so the instance carries state and dependencies that none of its methods read after construction.

**Steps**
1. For each member, list where it is read and written. Mark those that are touched only by the constructor or by methods that only the constructor calls.
2. Turn each marked parameter property (`private readonly serviceA: ServiceA`) into a plain constructor parameter.
3. Turn each marked field into a `const` inside the constructor, and each marked helper method into a local or module-level function that takes its inputs as parameters and returns its result.
4. Initialize the remaining fields where they are declared when they do not depend on constructor parameters, mark fields never reassigned after construction `readonly`, and drop the constructor if nothing is left in it.

**Traps**
- A field read from a template, a decorator or a subclass is not constructor-only. Search beyond the class before removing it.
- A field initializer must not read a parameter property (`= init(this.state)`); assign it in the constructor from the plain parameter instead.
- Do not move work out of the constructor into a lazy getter to save a field; that changes when the work happens.
- An instance that needs a dependency later must keep it. This card removes only what is unused after construction.

**Done when**
- Every field and parameter property is read by at least one method other than the constructor.
- No private method exists only to set state during construction.
