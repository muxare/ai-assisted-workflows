Turn untrusted input into precise domain types at the edge, once. Code past the boundary never re-checks it.

- Write a parser per input shape: `parse(raw) -> Result<DomainType, ParseError>`. The output type proves the data is valid (non-empty, in range, well-formed).
- Wrap meaningful primitives in value types (`Email`, `DeviceId`, `Money`) whose only constructor is the parser.
- Collect all field errors for user-facing input; fail fast for machine input.
- LLM output is untrusted input: parse it into a typed result immediately.
- Downstream functions take the parsed types, never raw strings or dictionaries.
