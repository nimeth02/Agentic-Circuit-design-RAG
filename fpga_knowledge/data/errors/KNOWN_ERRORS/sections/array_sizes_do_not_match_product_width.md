---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/array_sizes_do_not_match_product_width"
section_number: "2.1"
title: "Array sizes do not match / [Synth 8-690] width mismatch in assignment (a product is wider than its target)"
node_type: "section"
parent_id: "KNOWN_ERRORS/elaboration_and_runtime_errors"
pages: [1, 1]
content_type: "error_record"
---

# 2.1 Array sizes do not match / [Synth 8-690] width mismatch in assignment (a product is wider than its target)

**Stage:** run time (xsim) and synthesis · **Severity:** error · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message.** One line of code, as each tool reports it.

```text
xsim, when the line executes (xvhdl and xelab both pass):
ERROR: Array sizes do not match, left array has 24 elements, right array has 25 elements
Time: 5 ns  Iteration: 1  Process: /t05_tb/dut/line__12

Vivado synthesis:
ERROR: [Synth 8-690] width mismatch in assignment; target has 24 bits, source has 25 bits [v04.vhd:15]
ERROR: [Synth 8-285] failed synthesizing module 'v04' [v04.vhd:10]

xelab, when it can work out both widths itself:
ERROR: [VRFC 10-664] expression has 9 elements ; expected 8 [s12.vhd:15]
```

**Cause.** In `numeric_std` the width of a product is the sum of the operand widths. `+` and `-` give the width of the wider operand, with no carry bit.

```vhdl
-- m : signed(15 downto 0);  scale : unsigned(7 downto 0);  p : signed(23 downto 0)
p <= m * signed('0' & scale);     -- 16 + 9 = 25 bits into a 24-bit target
```

The demapper specification says "signed 16 x unsigned 8 -> signed 24-bit product". The unsigned operand needs a zero sign bit to become signed (4.3), which makes it 9 bits and the product 25.

**Fix.** Size the target as the sum of the operand widths.

```vhdl
signal i_mmsb_p_s4 : signed(24 downto 0);        -- llr_demap16.vhd:48
i_mmsb_p_s4 <= i_mmsb_s3 * signed('0' & ns_s3);  -- llr_demap16.vhd:135
```

Because the files compile, simulation finds this only when the line runs.
