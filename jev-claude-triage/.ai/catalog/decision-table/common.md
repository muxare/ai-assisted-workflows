Express the rules as data, not as an `if`/`switch` ladder.

- Put the rules in one table: each row is conditions -> outcome. Rows are evaluated in a documented order (first match wins, or most specific wins; say which in a comment).
- Use an explicit "any" marker for don't-care conditions instead of duplicating rows.
- The evaluator is a small pure function over the table. Rules never do I/O.
- Include a default/fallback row and test it.
- Write one test per row, plus a test that no two rows can match the same input if order should not matter.
