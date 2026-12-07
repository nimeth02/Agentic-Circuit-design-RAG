---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/vivado_12_584_no_ports_matched"
section_number: "6.1"
title: "[Vivado 12-584] No ports matched / [Vivado 12-4739] create_clock: No valid object(s) found (clock constraint on a port that does not exist)"
node_type: "section"
parent_id: "KNOWN_ERRORS/constraints_implementation_and_timing"
pages: [1, 1]
content_type: "error_record"
---

# 6.1 [Vivado 12-584] No ports matched / [Vivado 12-4739] create_clock: No valid object(s) found (clock constraint on a port that does not exist)

**Stage:** reading the XDC (synth_design) · **Severity:** WARNING and CRITICAL WARNING, the run continues · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message**

```text
WARNING: [Vivado 12-584] No ports matched 'clk'. [v05.xdc:1]
CRITICAL WARNING: [Vivado 12-4739] create_clock:No valid object(s) found for '-objects [get_ports clk]'. [v05.xdc:1]
```

**Cause.** The XDC names a port the design does not have. Here the constraint says `clk` and the entity's clock port is `aclk`.

```tcl
create_clock -period 10.000 -name aclk [get_ports clk]
```

**Why it matters.** The run goes on with no clock at all, so nothing is timed and nothing can fail. The timing report for this run:

```text
1. checking no_clock (16)
 There are 16 register/latch pins with no clock driven by root clock pin: aclk (HIGH)
    WNS(ns)      TNS(ns)  ...
         NA           NA  ...
There are no user specified timing constraints.
```

**Fix.** Use the port name from the entity.

```tcl
create_clock -period 10.000 -name aclk [get_ports aclk]
```

That is `constraints/llr_demap16.xdc` and `constraints/timing_recovery.xdc`.

**Check.** In `impl_out/timing_summary.rpt`: `checking no_clock (0)`, and WNS is a number, not `NA`.
