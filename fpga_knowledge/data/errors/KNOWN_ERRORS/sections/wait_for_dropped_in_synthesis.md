---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/wait_for_dropped_in_synthesis"
section_number: "5.7"
title: "`wait for` in RTL is dropped with no message"
node_type: "section"
parent_id: "KNOWN_ERRORS/vivado_synthesis_messages"
pages: [1, 1]
content_type: "error_record"
---

# 5.7 `wait for` in RTL is dropped with no message

**Stage:** synthesis (synth_design) · **Severity:** silent · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message.** None.

```vhdl
process
begin
  q <= d;
  wait for 10 ns;
end process;
```

```text
Synthesis finished with 0 errors, 0 critical warnings and 0 warnings.
Report Cell Usage:  IBUF 1, OBUF 1          (a plain wire from d to q)
```

**Cause.** Synthesis ignores delays: `wait for` and `after`. The simulation samples `d` every 10 ns; the hardware is a wire.

**Fix.** Use delays in testbenches only. In RTL, time is counted in clock cycles: use a register, or a counter of clock edges.
