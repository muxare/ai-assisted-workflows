# Decision table

**Fits when** the outcome is a function of a few inputs, and the branches only differ in which combination they test and which value they produce.

**Steps**
1. Name the inputs the branches read and the outcome they produce. Reduce each input to a small closed set of values first (a band, a tier, a flag).
2. Write the rules as rows of data: one row per combination, with the outcome. Keep the rows in the order the business would read them.
3. Replace the branching with one lookup over the rows. The first matching row wins.
4. State the default row explicitly. An input combination with no row must fail loudly or hit the named default.

**Traps**
- Branches that do work (call services, mutate state) are not rows. Have the table return what to do, and do it after the lookup.
- Do not encode ranges as nested comparisons inside the table. Classify the number into a band before the lookup.
- A table with two rows is an `if`. Leave it.

**Done when**
- Adding a rule means adding a row, with no new control flow.
- Each row can be covered by one test case named after the row.
