---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/iteration_limit_zero_delay_loop"
section_number: "2.4"
title: "FATAL_ERROR: Iteration limit 10000 is reached (zero-delay loop)"
node_type: "section"
parent_id: "KNOWN_ERRORS/elaboration_and_runtime_errors"
pages: [1, 1]
content_type: "error_record"
---

# 2.4 FATAL_ERROR: Iteration limit 10000 is reached (zero-delay loop)

**Stage:** run time (xsim) · **Severity:** fatal · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message**

```text
FATAL_ERROR: Iteration limit 10000 is reached. Possible zero delay oscillation detected where simulation time can not advance. Please check your source code. Note that the iteration limit can be changed using switch -maxdeltaid.
Time: 0 ps  Iteration: 10000
```

**Cause.** A signal depends on itself with no delay and no clock in between.

```vhdl
clk <= not clk;      -- a clock generator without a delay
```

The same happens with a combinational loop in RTL, for example a ready that depends on a valid that depends on that ready.

**Fix.** A testbench clock needs a delay, and a way to stop.

```vhdl
aclk <= not aclk after clk_period / 2 when not done else '0';   -- llr_demap16_tb.vhd:36
```

In RTL, break the loop with a register. Raising `-maxdeltaid` does not fix anything.
