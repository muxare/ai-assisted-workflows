Split the change into a pure core that decides and a thin shell that does I/O.

- The core takes values and returns values (or a description of effects to perform). No database, network, file system, clock, random numbers or logging in the core.
- The shell reads what the core needs, calls the core, then performs the effects. The shell has no branching business logic.
- Pass time and IDs in as parameters (or via the injected clock/ID provider the repo uses).
- Unit-test the core directly with plain values; test the shell with one or two integration tests.
- Prefer several small cores over one large one.
