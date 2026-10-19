Shape the transformation as a pipeline of small, named stages over the collection.

- Each stage does one thing (filter, map, group, aggregate) and has no side effects. Logging and I/O happen before or after the pipeline.
- Name non-trivial predicates and projections as functions instead of inline lambdas longer than one line.
- Name intermediate results when the pipeline exceeds about 6 operations; split into two named pipelines.
- Prefer a plain loop when grouping or joining logic becomes hard to read as a chain.
- Make large inputs stream (iterate lazily) instead of materialising everything.
