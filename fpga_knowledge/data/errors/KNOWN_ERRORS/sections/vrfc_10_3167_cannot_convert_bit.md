---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/vrfc_10_3167_cannot_convert_bit"
section_number: "1.11"
title: "[VRFC 10-3167] cannot convert type 'std_logic' to type 'unsigned' (one bit is not a vector)"
node_type: "section"
parent_id: "KNOWN_ERRORS/compile_errors"
pages: [1, 1]
content_type: "error_record"
---

# 1.11 [VRFC 10-3167] cannot convert type 'std_logic' to type 'unsigned' (one bit is not a vector)

**Stage:** compile (xvhdl) · **Severity:** error · **Source:** reproduced with Vivado 2020.1 xvhdl, VHDL-93, on 2026-12-01, in a Hardware Agent run (Task 4, viterbi_decoder); the fixes below compile with 0 errors

**Message**

```text
ERROR: [VRFC 10-3167] cannot convert type 'std_logic' to type 'unsigned' [d.vhd:20]
```

Also seen as `cannot convert type 'std_ulogic' to type 'unsigned'`.

**Cause.** A type conversion `unsigned(…)`, `signed(…)` or `std_logic_vector(…)` works only between array types. A single bit (`std_logic`) is not an array, so it cannot be converted to a vector, and there is no `to_integer` for one bit. One element of a vector, `v(k)` or `table(i)(k)`, is also a single bit.

```vhdl
-- surv_bit : std_logic;  n : integer
n := to_integer(unsigned(surv_bit));                    -- error
prev := to_integer(unsigned(survivors(ts)(cur))) * 2;   -- error: one element is one bit
```

**Fix.** Test the bit, or take a one-bit slice (a slice is an array).

```vhdl
if surv_bit = '1' then n := 1; else n := 0; end if;     -- clearest
n := to_integer(unsigned(v(0 downto 0)));               -- one-bit slice of a vector
```

**Not a fix.** Wrapping the bit another way: `unsigned'(surv_bit)`, `std_logic_vector(surv_bit)`, `to_unsigned(surv_bit, 1)`. In the source run the model tried four such variants in four fix rounds and none compiled. `u := "" & surv_bit;` is not a fix either: it is ambiguous and gives `[VRFC 10-724] found '2' definitions` (see 1.10).

For conversions between vectors and integers, see the table in 1.3.
