---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/axi_stream_stall"
section_number: "4.6"
title: "Output changes while stalled, or beats are lost or repeated (AXI-Stream backpressure)"
node_type: "section"
parent_id: "KNOWN_ERRORS/wrong_numbers_arithmetic_and_handshake"
pages: [1, 1]
content_type: "error_record"
---

# 4.6 Output changes while stalled, or beats are lost or repeated (AXI-Stream backpressure)

**Stage:** run time (testbench) · **Severity:** functional error · **Source:** design rule taken from the demapper example; no failure recorded

**Message.** No tool message. The demapper testbench reports one of these:

```text
cycle N: m_axis_tdata changed while stalled
missing output beats: expected N got M
unexpected output beat at cycle N
cycle N: s_axis_tready never rose (deadlock)
```

**Cause.** Only the valid bit is held when the output is stalled and the data registers keep moving, or an input is accepted while the pipeline cannot move.

**Fix.** One enable for the whole pipeline, and accept input only when that enable is high.

```vhdl
advance_i       <= m_axis_tready or not valid_pipe(7);   -- llr_demap16.vhd:80-82
s_axis_tready_i <= advance_i;
m_axis_tvalid_i <= valid_pipe(7);
...
elsif advance_i = '1' then                               -- llr_demap16.vhd:95: every stage is inside this
```

**Cost.** `s_axis_tready` now depends combinationally on `m_axis_tready`, a path straight through the block that the clock constraint does not time (see 6.4).
