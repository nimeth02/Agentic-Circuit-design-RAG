---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/route_35_328_timing_not_met"
section_number: "6.3"
title: "Timing not met: [Route 35-328] is only a WARNING and the script still finishes (non-project flow)"
node_type: "section"
parent_id: "KNOWN_ERRORS/constraints_implementation_and_timing"
pages: [1, 1]
content_type: "error_record"
---

# 6.3 Timing not met: [Route 35-328] is only a WARNING and the script still finishes (non-project flow)

**Stage:** route_design and the timing report · **Severity:** WARNING, the run continues · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message.** For a 32-bit four-term addition between registers with a 1 ns clock:

```text
INFO: [Place 30-746] Post Placement Timing Summary WNS=-2.551. For the most accurate timing information please run report_timing.
INFO: [Route 35-57] Estimated Timing Summary | WNS=-2.561 | TNS=-68.733| WHS=0.208  | THS=0.000  |
WARNING: [Route 35-328] Router estimated timing not met.
INFO: [Route 35-16] Router Completed Successfully
14 Infos, 1 Warnings, 0 Critical Warnings and 0 Errors encountered.
route_design completed successfully
```

The script runs to its end. The failure is stated only in the timing report:

```text
    WNS(ns)      TNS(ns)  TNS Failing Endpoints  TNS Total Endpoints
     -2.562      -68.736                     62                   64

Timing constraints are not met.

Slack (VIOLATED) :        -2.562ns  (required time - arrival time)
  Source:                 a_r_reg[0]/C
  Destination:            acc_reg[29]/D
  Requirement:            1.000ns  (clk rise@1.000ns - clk rise@0.000ns)
  Data Path Delay:        3.565ns  (logic 2.125ns (59.614%)  route 1.440ns (40.386%))
  Logic Levels:           9  (CARRY4=7 LUT4=1 LUT6=1)
```

**Cause.** Too much logic between two registers for the clock period. `Logic Levels` names it: here seven carry cells of one wide addition.

**Fix.** Add a register stage in that path: split the wide addition or the adder tree over two clocks, and register a multiplier's inputs and output.

**Check.** After every run read `impl_out/timing_summary.rpt` for `All user specified timing constraints are met.` and WNS ≥ 0. Do not rely on the exit code or on the absence of errors.

**In the examples.** Both meet 100 MHz: WNS 4.186 ns for the demapper and 3.137 ns for timing recovery. The slowest path in timing recovery is the five-term addition in stage 3 (`v1m_i_s3`, 6.701 ns, 8 logic levels, 5 carry cells), the first place to add a register for a faster clock.

**A second form.** `Timing constraints are not met.` with WNS `NA` and a negative WPWS is a pulse-width failure: the clock is faster than a primitive allows. Seen with a 2 ns clock on a DSP48E1:

```text
Min Period  n/a     DSP48E1/CLK  n/a            3.884         2.000       -1.884     DSP48_X4Y34  y_reg/CLK
```
