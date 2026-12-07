---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/rounding_off_by_one_on_negatives"
section_number: "4.4"
title: "Rounding is off by one count on negative values"
node_type: "section"
parent_id: "KNOWN_ERRORS/wrong_numbers_arithmetic_and_handshake"
pages: [1, 1]
content_type: "error_record"
---

# 4.4 Rounding is off by one count on negative values

**Stage:** run time · **Severity:** functional error · **Source:** behaviour reproduced with Vivado 2020.1 on 2026-11-18; fix taken from the examples

**Message.** No tool message. Checked in xsim 2020.1 on a `signed` value of −5:

```text
shift_right(-5, 1)      = -3      rounds down
-5 / 2                  = -2      rounds toward zero
shift_right(-5 + 1, 1)  = -2      add half, then shift: rounds half up
```

**Pattern.** Mismatches of exactly one count, only on negative results, or only on exact halves.

**Cause.** Three ways of dividing by a power of two round differently, and the design used a different one from the golden model.

**Fix.** Do what the specification says. For the demapper it is `r = (p + 4096) >>> 13`: add the rounding constant, then `shift_right` on a `signed`.

```vhdl
i_mmsb_sum_s5 <= i_mmsb_p_s4 + to_signed(4096, 25);   -- llr_demap16.vhd:142
i_mmsb_sh_s6  <= shift_right(i_mmsb_sum_s5, 13);      -- llr_demap16.vhd:149
```

Do not use `/ 8192`. In the MATLAB model use `floor((p + 4096) / 8192)`; `round()` rounds halves away from zero, which differs on negative halves.
