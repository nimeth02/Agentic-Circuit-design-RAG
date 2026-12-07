---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/closed_loop_needs_tolerance"
section_number: "3.5"
title: "False failures when a closed loop is compared bit for bit"
node_type: "section"
parent_id: "KNOWN_ERRORS/testbench_and_test_vector_errors"
pages: [1, 1]
content_type: "error_record"
---

# 3.5 False failures when a closed loop is compared bit for bit

**Stage:** run time (testbench) · **Severity:** testbench error · **Source:** design rule taken from the examples; no failure recorded

**Message.** No tool message. Mismatches of a few counts on most beats, largest at the start.

**Cause.** A fixed-point design with feedback does not follow a floating-point model bit for bit. Each rounding difference is fed back, and the first beats differ while the loop settles.

**Fix.** Compare with a settling period and a tolerance, as `data/examples/timing recovery/tb/timing_recovery_tb.vhd` does.

| Setting | Value | Lines |
|---|---|---|
| Beats skipped at the start (`SETTLE_BEATS`) | 64 | 54, 97 |
| Tolerance on I and Q (`TOL_SYM`) | ±4 counts | 55, 102 |
| Tolerance on mu (`TOL_MU`), compared with wrap-around at 256 | ±16 | 56, 111-117 |
| Allowed difference in beat count | up to 2 % of the beats; a difference of 1 always passes | 185 |

**Limit.** A tolerance also hides real errors. This test uses clean stimulus only: no noise, no sample-rate error and no timing offset (`gen_test_vectors.m:4-5`). A pass shows agreement with the model on a clean signal; it does not show the lock, EVM or symbol-error criteria of the specification.
