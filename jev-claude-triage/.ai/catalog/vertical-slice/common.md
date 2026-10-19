Put everything for this feature in one feature folder: request/command, handler, validation, response, and tests.

- Do not add a shared Service/Repository layer for a single feature. Talk to the data store directly from the handler unless the repo already has a pattern for it.
- Minimise coupling between slices; maximise cohesion inside one. Sharing a helper between slices is fine once three slices need it.
- Name the folder and files after the use case (`Orders/PlaceOrder`), not after technical layers.
- If the slice grows real domain rules, push those rules into a pure function or domain type inside the slice.
