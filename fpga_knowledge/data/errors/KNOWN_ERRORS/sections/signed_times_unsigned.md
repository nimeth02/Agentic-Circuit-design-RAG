---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/signed_times_unsigned"
section_number: "4.3"
title: "Signed times unsigned: the unsigned operand is read as negative"
node_type: "section"
parent_id: "KNOWN_ERRORS/wrong_numbers_arithmetic_and_handshake"
pages: [1, 1]
content_type: "error_record"
---

# 4.3 Signed times unsigned: the unsigned operand is read as negative

**Stage:** run time · **Severity:** functional error · **Source:** behaviour reproduced with Vivado 2020.1 on 2026-11-18; fix taken from the examples

**Message.** No tool message. Checked in xsim 2020.1, with `m = 8192` and `scale = 200` (an `unsigned(7 downto 0)`):

```text
m * signed(scale)        = -458752
m * signed('0' & scale)  = 1638400
```

**Pattern.** Correct while the unsigned operand is below 128, sign flipped from 128 up. In the demapper that is a noise scale of 2.0 or more in Q2.6.

**Cause.** `signed(scale)` reinterprets the bits, so 200 becomes −56.

**Fix.** Add a zero sign bit first.

```vhdl
i_mmsb_p_s4 <= i_mmsb_s3 * signed('0' & ns_s3);   -- llr_demap16.vhd:135
```

The operand is now 9 bits and the product 25 (see 2.1).
