Model the process as a chain of named steps. Each step returns success or a typed domain error, and the first failure short-circuits the rest.

- One step = one named function with a domain name (`ValidateOrder`, `PriceOrder`). No anonymous multi-line lambdas in the chain.
- Keep a chain to 7 steps or fewer. Beyond that, extract a named sub-workflow and chain that.
- Steps that decide are pure. Steps that do I/O sit at the start (load) or end (persist) of the chain, not in the middle.
- Use Results only for expected business failures. Infrastructure faults stay exceptions.
- Translate the final error to the outside world (HTTP status, message) in exactly one place.
