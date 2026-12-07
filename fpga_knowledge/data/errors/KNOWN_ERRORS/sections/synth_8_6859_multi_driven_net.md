---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/synth_8_6859_multi_driven_net"
section_number: "5.2"
title: "[Synth 8-6859] multi-driven net / [DRC MDRV-1] Multiple Driver Nets"
node_type: "section"
parent_id: "KNOWN_ERRORS/vivado_synthesis_messages"
pages: [1, 1]
content_type: "error_record"
---

# 5.2 [Synth 8-6859] multi-driven net / [DRC MDRV-1] Multiple Driver Nets

**Stage:** synthesis, then opt_design · **Severity:** CRITICAL WARNING, then ERROR · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message**

```text
synth_design ("completed successfully", 0 errors, 2 critical warnings):
CRITICAL WARNING: [Synth 8-6859] multi-driven net on pin q_OBUF with 1st driver pin 'r_reg__0/Q' [v02.vhd:14]
CRITICAL WARNING: [Synth 8-6859] multi-driven net on pin q_OBUF with 2nd driver pin 'r_reg/Q' [v02.vhd:20]

opt_design:
ERROR: [DRC MDRV-1] Multiple Driver Nets: Net q_OBUF has multiple drivers: r_reg__0/Q, and r_reg/Q.
ERROR: [Vivado_Tcl 4-78] Error(s) found during DRC. Opt_design not run.
ERROR: [Common 17-39] 'opt_design' failed due to earlier errors.
```

**Cause.** One signal is assigned in two processes. The two `file:line` references in the `Synth 8-6859` lines point at the two assignments.

```vhdl
p1: process(clk) begin if rising_edge(clk) then r <= a; end if; end process;
p2: process(clk) begin if rising_edge(clk) then r <= b; end if; end process;
```

**Fix.** Assign each signal in exactly one process. In simulation the same mistake shows as `'X'` with no message (2.6).

**Check.** The specification says "No multi-driven nets allowed". Synthesis does not fail on this; the run stops one step later, in `opt_design`.
