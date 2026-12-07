---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/drc_nstd_1_ucio_1_write_bitstream"
section_number: "6.5"
title: "[DRC NSTD-1] Unspecified I/O Standard / [DRC UCIO-1] Unconstrained Logical Port (write_bitstream without pin constraints)"
node_type: "section"
parent_id: "KNOWN_ERRORS/constraints_implementation_and_timing"
pages: [1, 1]
content_type: "error_record"
---

# 6.5 [DRC NSTD-1] Unspecified I/O Standard / [DRC UCIO-1] Unconstrained Logical Port (write_bitstream without pin constraints)

**Stage:** write_bitstream · **Severity:** ERROR · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message.** Shortened; each message goes on to explain the risk and names the ports.

```text
ERROR: [DRC NSTD-1] Unspecified I/O Standard: 110 out of 110 logical ports use I/O standard (IOSTANDARD) value 'DEFAULT', instead of a user assigned specific value. …
ERROR: [DRC UCIO-1] Unconstrained Logical Port: 110 out of 110 logical ports have no user assigned specific location constraint (LOC). …
WARNING: [DRC ZPS7-1] PS7 block required: The PS7 cell must be used in this Zynq design in order to enable correct default configuration.
ERROR: [Vivado 12-1345] Error(s) found during DRC. Bitgen not run.
ERROR: [Common 17-39] 'write_bitstream' failed due to earlier errors.
```

**Cause.** A bitstream needs a package pin and an I/O standard for every port. The design had a clock constraint only.

**Fix.** A processing block is not a chip: do not write a bitstream for it. Put it inside a top level that has the board's pin constraints, and, on a Zynq part, the PS7 cell.

Both messages offer a command that downgrades the check (`set_property SEVERITY {Warning} [get_drc_checks NSTD-1]`). That produces a bitstream with pins chosen by the tool, which must not be loaded on a board.

**In the examples.** `scripts/synth_impl.tcl` stops at `write_checkpoint` and writes no bitstream.
