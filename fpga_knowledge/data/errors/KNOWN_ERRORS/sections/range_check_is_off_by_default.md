---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/range_check_is_off_by_default"
section_number: "2.7"
title: "Out-of-range integer or array index passes silently in xsim"
node_type: "section"
parent_id: "KNOWN_ERRORS/elaboration_and_runtime_errors"
pages: [1, 1]
content_type: "error_record"
---

# 2.7 Out-of-range integer or array index passes silently in xsim

**Stage:** run time (xsim) · **Severity:** silent · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message.** None by default. Checked in xsim 2020.1:

```text
signal cnt : integer range 0 to 9;  incremented every clock
default:             cnt after 15 clocks = 15, no message
xelab --rangecheck:  ERROR: runtime range check value 10 is out of valid range 0 to 9
                     Time: 95 ns  Iteration: 0  Process: /t15/line__12

type beat_array is array (0 to 3) of integer;  five writes, index 0 to 4
default and --rangecheck: no message
```

**Cause.** xsim does not check ranges at run time unless `xelab` is given `--rangecheck`, and in this test even that did not catch the array index.

**Why it matters.** Synthesis sizes the hardware from the declared range: `range 0 to 9` becomes 4 bits, which wrap after 15. The simulation above keeps counting, so the two disagree.

**Fix.** Elaborate with `xelab --rangecheck`, and guard array writes in the code.

```vhdl
if v_m_axis_tvalid = 1 and n_exp < 1024 then     -- timing_recovery_tb.vhd:146
  exp_tdata(n_exp) := v_m_axis_tdata;
```

**In the examples.** `llr_demap16_tb.vhd:100-103` writes `exp_beats(n_exp)` into `array (0 to 1023)` without that guard. It is correct for the 44 rows it has and wrong beyond 1024 beats.
