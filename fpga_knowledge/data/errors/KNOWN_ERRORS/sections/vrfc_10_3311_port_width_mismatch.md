---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/vrfc_10_3311_port_width_mismatch"
section_number: "2.3"
title: "[VRFC 10-3311] expression has N elements ; formal expects M (signal width differs from the port)"
node_type: "section"
parent_id: "KNOWN_ERRORS/elaboration_and_runtime_errors"
pages: [1, 1]
content_type: "error_record"
---

# 2.3 [VRFC 10-3311] expression has N elements ; formal expects M (signal width differs from the port)

**Stage:** elaboration (xelab) · **Severity:** error · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message**

```text
ERROR: [VRFC 10-3311] expression has 8 elements ; formal 'd' expects 16 [s07_tb_b.vhd:11]
ERROR: [XSIM 43-3321] Static elaboration of top level VHDL design unit s07_tb_b in library work failed.
```

**Cause.** A testbench signal is narrower or wider than the port it is connected to. `xvhdl` accepts it; `xelab` does not.

**Fix.** Take the widths from the entity.

| Design | Port | Width |
|---|---|---|
| llr_demap16 | s_axis_tdata | 32 |
| llr_demap16 | m_axis_tdata | 24 |
| timing_recovery | s_axis_tdata, m_axis_tdata | 24 |
| timing_recovery | m_axis_tuser | 8 |
