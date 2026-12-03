# Draft card: `focused-try`

Merged on 2026-12-02 for plan item 10 from the TypeScript draft `focused-try` (`style-catalog/typescript.md`, section 1.2) and the Python draft (`style-catalog/python.md`, section 6). The card landed in the live catalog on 2026-12-03, in the first TypeScript batch of item 10: the live card is `catalog/cards/focused-try.md`, and that file, not this draft, is now the one to change. The smell and the entry were landed with `languages = ["typescript"]` only, so the Python steps stay in the live card but are not offered until their languages' batches land; a comment under the card's title says so.

## Header

```toml
[smells.wide_try]
cue = "a try block of 5 or more statements in which only 1 or 2 calls can throw what the catch handles"
points_to = ["focused-try"]
weight = 2
languages = ["typescript", "python"]

[entries.focused-try]
kind = "idiom"
languages = ["typescript", "python"]
title = "Focused try blocks"
summary = "A try wraps far more than can throw; shrink it to the calls the catch is for, so the reader sees what fails and how."
```

Sources per language:

| Language | Guide | Section | Link |
|---|---|---|---|
| TypeScript | Google TypeScript Style Guide | Control structures, "Keep try blocks focused" | https://google.github.io/styleguide/tsguide.html#keep-try-blocks-focused |
| TypeScript | Google TypeScript Style Guide | "Exception handling" (catch assumes `Error`, chain with `cause`) | https://google.github.io/styleguide/tsguide.html#exception-handling |
| Python | PEP 8 | Programming Recommendations ("limit the try clause to the absolute minimum amount of code necessary") | https://peps.python.org/pep-0008/#programming-recommendations |
| Python | Google Python Style Guide | 2.4 Exceptions ("Minimize the amount of code in a try/except block") | https://google.github.io/styleguide/pyguide.html#24-exceptions |

All four links were checked by the language passes on 2026-12-02 and were not fetched again for this merge.

## Card

```markdown
# Focused try blocks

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
```

## Merge notes

The Python pass wrote its draft to be merged into the TypeScript one line by line, and the two agree on structure: the same four steps, the same cue and weight, and the same "Done when". The cue is the TypeScript cue unchanged, which the Python draft also adopted. It says "throw" and "catch", which reads naturally for TypeScript and is plain enough for Python's raise and except; a cue that named both keywords would be longer without being more countable. In the card's prose, "handler" replaces the drafts' `catch` and `except` wherever the sentence is about both languages, so neither language reads as a translation of the other.

Steps 1 and 3 are identical in the two drafts and were kept as written. Steps 2 and 4 are where the languages genuinely diverge, as `crossroads-style-catalog.md` notes, so each carries one sentence per language. Step 2 takes Python's three destinations (before, `else:`, after the whole statement) from the Python draft and the `const` from a helper or `let` before the `try` from the TypeScript draft, and says why TypeScript needs them: it has no `else` clause. Step 4 joins the Python draft's "catch the narrowest type" and `raise … from err` with the TypeScript draft's `assertIsError` or `instanceof Error` and `{cause: e}`. The TypeScript draft has no "catch the narrowest type" line because a TypeScript `catch` cannot filter by type; narrowing there happens in step 3 by splitting the handler, which the card already covers.

The traps are the union of both drafts. The `return` inside the `try` trap came from Python only, but the same problem exists in TypeScript, so it was generalised with a destination per language. The loop trap appeared in both with slightly different wording; the Python wording was kept because it states the condition (same handler) under which one outer `try` is fine, while the TypeScript wording's "readability or speed" was dropped since speed is not something the card asks the author to measure. The `typeof e === 'string'` trap is TypeScript-only and is marked so. The railway trap and the short-`try` trap were the same in both drafts. Nothing of substance was dropped.

The kind is `idiom`, decided on 2026-12-02: in `lib/crossroads/config.py` the kind is only a required label and no code branches on it, while the scoping by language is done by `languages`, so a language-neutral entry is an idiom whose `languages` list has more than one language.

On JavaScript, `crossroads-style-catalog.md` ("A mismatch found on the way") says this entry applies to JavaScript unchanged. For this card that holds. Nothing in the TypeScript sentences depends on type annotations: `instanceof Error` is a runtime check, an `assertIsError` helper is ordinary code, and the `const`/`let` move is the same. The one caveat is that `new Error('…', {cause: e})` needs an ES2022 runtime (Node 16.9 or later, current browsers); on an older target the cause is silently ignored. That is equally true of TypeScript compiled to an older target, so it is not a reason to treat JavaScript differently. Adding `javascript` to this entry's `languages`, or letting the catalog treat `javascript` as `typescript`, needs no change to the card.

Open questions. First, whether the threshold of five statements suits Python, where a `try` with `else:` and `finally:` can be long for good reasons; the cue counts only the `try` clause, which is what PEP 8 limits, but that should be confirmed on a real Python unit before it lands. Second, whether the `cause` caveat for older runtimes deserves a trap line; it was left out because the Google TypeScript guide recommends `cause` without qualification.
