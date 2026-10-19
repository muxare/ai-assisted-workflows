Model the consistency boundary as an aggregate that protects its own invariants.

- One aggregate root. Callers change it only through intention-revealing methods (`order.Ship(trackingNo)`), never by setting properties.
- Every method checks invariants and either applies the change or returns/raises a domain error. The aggregate is never left invalid.
- Keep aggregates small; reference other aggregates by ID, not by object.
- Raise domain events for things other parts of the system react to; handle them outside the aggregate.
- One aggregate per transaction.
