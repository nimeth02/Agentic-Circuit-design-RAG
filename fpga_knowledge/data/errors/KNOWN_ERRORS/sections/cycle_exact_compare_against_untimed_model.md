---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/cycle_exact_compare_against_untimed_model"
section_number: "3.4"
title: "Every beat mismatches: cycle-by-cycle comparison against a golden model without latency"
node_type: "section"
parent_id: "KNOWN_ERRORS/testbench_and_test_vector_errors"
pages: [1, 1]
content_type: "error_record"
---

# 3.4 Every beat mismatches: cycle-by-cycle comparison against a golden model without latency

**Stage:** run time (testbench) · **Severity:** testbench error · **Source:** design rule taken from the examples; no failure recorded

**Message.** No tool message. The testbench reports a mismatch on every row.

**Cause.** The golden CSV is written by a model that has no pipeline. In both examples `test_vectors_out.csv` shows `m_axis_tvalid = 1` on the same row as the input that caused it (cycle 4, the first input). The RTL answers later: 8 clocks in the demapper, 10 stages in timing recovery.

**Fix.** Compare beat by beat, in order, and ignore the cycle number.

1. Read the whole output file and keep the rows with `m_axis_tvalid = 1` as the expected beats (`llr_demap16_tb.vhd:96-104`).
2. Drive the inputs, and check each output beat the design delivers against the next expected one (`:127-140`).
3. At the end, check the count: `missing output beats` or `unexpected output beat` (`:128-130, 192-195`).

Sample on the clock edge and drive after it, so the testbench never races the design.

```vhdl
wait until rising_edge(aclk);          -- llr_demap16_tb.vhd:120-125
dut_m_axis_tvalid := m_axis_tvalid;    -- the values the design held at this edge
dut_m_axis_tdata  := m_axis_tdata;
wait for 1 ns;                         -- new inputs are driven after this
```
