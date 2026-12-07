---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/abs_of_most_negative_value"
section_number: "4.2"
title: "abs of the most negative value is still negative"
node_type: "section"
parent_id: "KNOWN_ERRORS/wrong_numbers_arithmetic_and_handshake"
pages: [1, 1]
content_type: "error_record"
---

# 4.2 abs of the most negative value is still negative

**Stage:** run time · **Severity:** functional error · **Source:** behaviour reproduced with Vivado 2020.1 on 2026-11-18; fix taken from the examples

**Message.** No tool message. Checked in xsim 2020.1:

```text
abs(to_signed(-2048, 12))             = -2048
abs(resize(to_signed(-2048, 12), 13)) =  2048
```

**Pattern.** Wrong for exactly one input value: full-scale negative.

**Cause.** +2048 does not fit in 12 bits two's complement, so `abs` returns the same bit pattern.

**Fix.** Widen by one bit before `abs`.

```vhdl
abs_i_s2 <= unsigned(abs(resize(i_s1, 13)));    -- llr_demap16.vhd:103, 12 -> 13 bits
```
