---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/vrfc_10_724_ambiguous_overload"
section_number: "1.10"
title: "[VRFC 10-724] found '2' definitions of operator (a literal or concatenation fits more than one type; qualify it with a tick)"
node_type: "section"
parent_id: "KNOWN_ERRORS/compile_errors"
pages: [1, 1]
content_type: "error_record"
---

# 1.10 [VRFC 10-724] found '2' definitions of operator (a literal or concatenation fits more than one type; qualify it with a tick)

**Stage:** compile (xvhdl) · **Severity:** error · **Source:** the [VRFC 10-724] message of 1.3 with a count of 2 or more; written on 2026-12-01, not reproduced with Vivado

**Message**

```text
ERROR: [VRFC 10-724] found '2' definitions of operator "=", cannot determine exact overloaded matching definition for "=" [tb.vhd:41]
```

The count can be 2 or more, and the name can be any overloaded operator or subprogram (`"="`, `"&"`, `write`).

**Cause.** The opposite of 1.3: more than one definition fits, and VHDL does not choose between them. It happens when an operand has no type of its own:

- a string or bit-string literal such as `"11"` or `x"0F"` fits every array of characters: `std_logic_vector`, `unsigned`, `signed`, `bit_vector`, `string`
- a concatenation of two `std_logic` signals, `a & b`, can be any of the `std_logic` array types
- `write(l, "done")` from `std.textio` fits both the `write` for `string` and the `write` for `bit_vector`

```vhdl
-- a, b : std_logic;  l : line
if a & b = "11" then ...    -- "&" and "=" exist for std_logic_vector, unsigned and signed
write(l, "done");           -- string or bit_vector?
```

**Fix.** Name the type with a qualified expression: the type, a tick (`'`) and the operand in brackets.

```vhdl
if std_logic_vector'(a & b) = "11" then ...
write(l, string'("done"));
```

| Write | What it does |
|---|---|
| `std_logic_vector'(x)` (qualification, with a tick) | says which type `x` already is; for literals, aggregates and concatenations |
| `std_logic_vector(x)` (conversion, no tick) | changes `x` from a closely related type, such as `unsigned` (see 1.3) |
