---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/logic_removed_without_message"
section_number: "5.6"
title: "Logic disappears with no message (registers that reach no output are removed)"
node_type: "section"
parent_id: "KNOWN_ERRORS/vivado_synthesis_messages"
pages: [1, 1]
content_type: "error_record"
---

# 5.6 Logic disappears with no message (registers that reach no output are removed)

**Stage:** synthesis (synth_design) · **Severity:** silent · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message.** None. For a design with a counter and a data register whose values never reach an output, and outputs tied to `'0'`:

```text
Synthesis finished with 0 errors, 0 critical warnings and 0 warnings.
Report Cell Usage:  OBUF 8
Slice LUTs 0, Slice Registers 0
```

**Cause.** Synthesis removes everything that does not affect an output. That happens to a whole pipeline when the last stage is not connected to the output port, or the output is driven from the wrong signal or a constant.

**Pattern.** Far fewer LUTs and registers than expected, no DSPs, and timing met with a very large margin.

**Fix.** Compare `impl_out/utilization.rpt` with what the design should need. The examples as reference:

| Design | LUTs | Registers | DSP48E1 |
|---|---|---|---|
| llr_demap16 | 188 | 210 | 4 |
| timing_recovery | 700 | 645 | 10 |
