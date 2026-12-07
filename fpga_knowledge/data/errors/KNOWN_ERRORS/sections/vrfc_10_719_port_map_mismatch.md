---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/vrfc_10_719_port_map_mismatch"
section_number: "1.9"
title: "[VRFC 10-719] formal port is not declared / [VRFC 10-2987] is not compiled in library 'work' (instance does not match the entity)"
node_type: "section"
parent_id: "KNOWN_ERRORS/compile_errors"
pages: [1, 1]
content_type: "error_record"
---

# 1.9 [VRFC 10-719] formal port is not declared / [VRFC 10-2987] is not compiled in library 'work' (instance does not match the entity)

**Stage:** compile (xvhdl) · **Severity:** error · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message**

```text
ERROR: [VRFC 10-719] formal port/generic <tlast> is not declared in <s07> [s07_tb_a.vhd:11]
ERROR: [VRFC 10-2987] 'missing_dut' is not compiled in library 'work' [s06_tb.vhd:10]
```

**Cause.**

- `10-719`: the port map names a port the entity does not have. Typical when the testbench is written from the specification and not from the entity, for example `m_axis_tlast` on a design whose specification says no `tlast`.
- `10-2987`: `entity work.missing_dut` is instantiated, but that entity was not compiled before the testbench, or its name is misspelled.

**Fix.** Compile the design before the testbench, and copy the port list from the entity declaration.

```text
xvhdl src/llr_demap16.vhd tb/llr_demap16_tb.vhd
```
