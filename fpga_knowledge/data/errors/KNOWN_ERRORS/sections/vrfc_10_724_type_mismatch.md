---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/vrfc_10_724_type_mismatch"
section_number: "1.3"
title: "[VRFC 10-724] found '0' definitions of operator / [VRFC 10-1471] type error (signed, std_logic_vector and integer mixed)"
node_type: "section"
parent_id: "KNOWN_ERRORS/compile_errors"
pages: [1, 1]
content_type: "error_record"
---

# 1.3 [VRFC 10-724] found '0' definitions of operator / [VRFC 10-1471] type error (signed, std_logic_vector and integer mixed)

**Stage:** compile (xvhdl) · **Severity:** error · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message**

```text
ERROR: [VRFC 10-724] found '0' definitions of operator "+", cannot determine exact overloaded matching definition for "+" [s03.vhd:13]
ERROR: [VRFC 10-1471] type error near a ; current type signed; expected type integer [s03.vhd:14]
```

**Cause.** VHDL does not convert between types by itself.

```vhdl
-- a, b : signed(7 downto 0);  y : std_logic_vector(8 downto 0);  n : integer
y <= resize(a, 9) + resize(b, 9);   -- the sum is signed, y is std_logic_vector
n <= a;                             -- a signed is not an integer
```

For the first line the parser looks for a `+` that returns `std_logic_vector`, finds none, and says `found '0' definitions`.

**Fix.** Convert explicitly.

```vhdl
y <= std_logic_vector(resize(a, 9) + resize(b, 9));
n <= to_integer(a);
```

| From | To | Write |
|---|---|---|
| std_logic_vector | signed / unsigned | `signed(x)` / `unsigned(x)` |
| signed / unsigned | std_logic_vector | `std_logic_vector(x)` |
| integer | signed / unsigned | `to_signed(i, width)` / `to_unsigned(i, width)` |
| signed / unsigned | integer | `to_integer(x)` |
| unsigned | signed | `signed('0' & x)`, one bit wider (see 4.3) |

**In the examples.** `i_s1 <= signed(s_axis_tdata(31 downto 20));` and `m_axis_tdata <= std_logic_vector(b3_s8 & b2_s8 & b1_s8 & b0_s8);` in `data/examples/demapper/src/llr_demap16.vhd:97, 87`.
