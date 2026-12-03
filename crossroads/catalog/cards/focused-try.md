# Focused try blocks

<!-- Scope: catalog.toml offers this entry for TypeScript (and JavaScript) units only, since the TypeScript batch of 2026-12-03. The Python lines are kept on purpose for when the Python batch lands; on a TypeScript or JavaScript unit, follow the general and TypeScript parts. -->

**Fits when** a `try` block wraps many statements, only a few of which can throw what its handler catches, so the reader cannot tell which call the handler is for, or one handler deals with failures from unrelated calls.

**Steps**
1. List the calls inside the `try` that can throw, and for each, what the handler does with its failure.
2. Move every statement that cannot throw out of the `try`: before it if it prepares input. For the statements that use the result, Python has the `else:` clause, which runs only when nothing was raised, and anything that runs either way goes after the whole statement. TypeScript has no `else`, so carry the result out in a `const` assigned from a small helper, or a `let` declared just before the `try`, and use it after the block.
3. If two calls need different handling, give each its own `try`, or move each into a helper that handles its own failure.
4. Narrow each handler and keep the cause when rethrowing. In Python, catch the narrowest type the remaining call raises, and re-raise as another type with `raise NewError(...) from err`. In TypeScript, treat the caught value as an `Error` (an `assertIsError` helper, or `instanceof Error`), and rethrow as `new Error('…', {cause: e})`.

**Traps**
- A `return` inside the `try` hides the success path among the risky calls. Move it to `else:` in Python, or after the block in TypeScript.
- Do not split a `try` inside a loop into one per iteration when one around the whole loop reads better and the handler is the same.
- In TypeScript, do not add `typeof e === 'string'` branches unless a named API is known to throw non-Errors; say which one in a comment.
- A handler that turns the failure into a return value in several places is a railway shape, not this one.
- Leave a short `try` alone when moving code out would need a temporary variable that makes it harder to read.

**Done when**
- Every statement left inside a `try` can throw something its handler catches.
- Each handler deals with failures from one kind of call, and rethrows keep the original (`from err` in Python, `cause` in TypeScript).
