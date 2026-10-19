"""Smell ids the analyzer can report. Catalog entries reference these in `signals = [...]`.

Kept free of tree-sitter imports so `triage validate` and CI triage work without the parser installed.
"""

SMELLS = {
    # point at a catalog entry (via catalog.toml `signals`)
    "state_dispatch": "Branches on a state-like field and changes or rejects it per state",
    "if_ladder": "Long if/else chain combining several inputs",
    "lookup_switch": "Switch or if-chain where every branch only returns or assigns a literal",
    "manual_collection_loop": "Loop that builds a list, set or totals by hand",
    "interleaved_error_checks": "Steps interleaved with early returns, throws or catch-to-value",
    "repeated_guards": "Several guard clauses validating raw parameters",
    "raw_input_types": "Loosely typed inputs (any, object, dynamic, dict[str, Any])",
    "unstructured_concurrency": "Fire-and-forget tasks, async void, timers or blocking waits",
    "io_mixed_with_logic": "Branching logic mixed with I/O, the clock or randomness",
    "vendor_call_in_logic": "HTTP client or SDK called directly outside an adapter",
    "anemic_model": "Class with public setters that other code mutates",
    # generic: raise the rank, no entry of their own
    "deep_nesting": "Deeply nested control flow",
    "long_function": "Long function",
    "high_cognitive": "High cognitive complexity",
}

GENERIC = {"deep_nesting", "long_function", "high_cognitive"}
