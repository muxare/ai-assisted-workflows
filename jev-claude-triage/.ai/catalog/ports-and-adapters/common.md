Keep the external system behind a port the application owns.

- Define the port in the application's terms (what it needs), not the vendor's API shape.
- The adapter translates both ways and is the only place vendor types, SDKs or wire formats appear. Vendor types never leak inward.
- Parse responses into domain types inside the adapter; map vendor errors to the port's error type.
- Retries, timeouts and circuit breaking live in the adapter (or a decorator around it), not in callers.
- One port per capability, not one per class. Do not create a port for something with a single in-process implementation and no test need.
- Test the core against a fake port; test the adapter against recorded or sandbox responses.
