Every concurrent task has an owner scope that waits for it, cancels it, and sees its errors.

- No fire-and-forget. A function that starts concurrent work does not return until that work finished or was cancelled.
- Pass cancellation and timeouts down to every I/O call.
- Bound all queues, channels and parallelism (max degree of parallelism, bounded channel capacity).
- Decide explicitly what one failed child does to its siblings (cancel all, or collect errors) and test it.
- Shared mutable state between tasks is not allowed; communicate with messages or return values.
