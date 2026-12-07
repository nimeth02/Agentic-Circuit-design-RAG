---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/xsim_43_3249_signal_driven_twice"
section_number: "2.6"
title: "One signal driven by two processes: 'X' in simulation, [XSIM 43-3249] for unresolved types"
node_type: "section"
parent_id: "KNOWN_ERRORS/elaboration_and_runtime_errors"
pages: [1, 1]
content_type: "error_record"
---

# 2.6 One signal driven by two processes: 'X' in simulation, [XSIM 43-3249] for unresolved types

**Stage:** elaboration and run time · **Severity:** silent for `std_logic`, error otherwise · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message**

```text
std_logic, signed, unsigned: no message. One process drives '0', the other '1':
Note: r = 'X'

integer, boolean and other unresolved types (xelab):
ERROR: [XSIM 43-3249] File s13b.vhd, line 8. Unresolved signal "n" is multiply driven.
```

Synthesis reports the same mistake as `[Synth 8-6859]`, see 5.2.

**Cause.** The signal is assigned in two processes. It usually happens when a reset is put in one process and the logic in another, or when a line is copied into a second process during a rewrite.

**Fix.** Assign each signal in exactly one process.

**In the examples.** In `timing_recovery.vhd`, `strobe_s2` and `mu_s2` are assigned only in `p_loop` (lines 326-343), although the other stage-2 registers are in `p_s2`. Adding them to `p_s2` as well would cause this error.
