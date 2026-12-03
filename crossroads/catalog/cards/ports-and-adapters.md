# Ports and adapters

**Fits when** business logic calls a vendor SDK or an HTTP client directly, so the vendor's types and failures leak into the logic.

**Steps**
1. Write down what the logic needs from the outside, in the logic's own words: one small interface (the port) with domain types in and out. In Go, the port is a small unexported interface in the consumer's package, with only the methods the logic calls.
2. Move the vendor calls into a class or module that implements the port (the adapter). Translate the vendor's types and errors there.
3. Give the logic the port through its constructor or parameters. The logic imports nothing from the vendor.
4. Test the logic with a hand-written fake of the port.

**Traps**
- A port that mirrors the vendor's API method for method is a wrapper, not a port. Shape it after what the logic asks for.
- Do not add a port for something with one caller and no logic around it. A thin function is enough.
- Keep retries, authentication and paging inside the adapter.

**Done when**
- The unit compiles with the vendor package removed from its imports.
- Replacing the vendor means writing one new adapter and changing no logic.
