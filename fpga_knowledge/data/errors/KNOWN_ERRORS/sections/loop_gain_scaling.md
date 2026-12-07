---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/loop_gain_scaling"
section_number: "4.5"
title: "Loop gain off by a power of two (fixed-point scaling in a feedback loop)"
node_type: "section"
parent_id: "KNOWN_ERRORS/wrong_numbers_arithmetic_and_handshake"
pages: [1, 1]
content_type: "error_record"
---

# 4.5 Loop gain off by a power of two (fixed-point scaling in a feedback loop)

**Stage:** run time · **Severity:** functional error · **Source:** design rule taken from the timing recovery example; no failure recorded

**Message.** No tool message. The loop never locks or oscillates, and the mismatches in `m_axis_tuser` (mu) grow instead of settling.

**Cause.** The gains are given for real values: K1 = 2^-7 and K2 = 2^-15. In the RTL the error `e` and the loop state have different numbers of fractional bits, and the shift has to include the difference.

| Quantity | Fractional bits |
|---|---|
| error `e`, a Q1.11 × Q.11 product | 22 |
| `eta`, `v`, `acc` (`ETA_F`) | 30 |
| difference | 8 |

So K1 becomes a shift by 8 − 7 = 1 to the left, and K2 a shift by 15 − 8 = 7 to the right.

```vhdl
e_w      := resize(e_s10, ETA_W);              -- timing_recovery.vhd:352-355
acc_next := acc_r + shift_right(e_w, 7);       -- acc = acc + K2 * e
acc_r    <= acc_next;
v_r      <= shift_left(e_w, 1) + acc_next;     -- v = K1 * e + acc
```

**Also.** The state needs enough fractional bits that K2 · e is not rounded to zero, or the integrator never moves and the loop cannot follow a sample-rate offset. The specification states this; the design uses `ETA_F = 30`.
