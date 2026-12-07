---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/vrfc_10_3202_read_out_port"
section_number: "1.1"
title: "[VRFC 10-3202] cannot read from 'out' object (reading an output port in VHDL-93)"
node_type: "section"
parent_id: "KNOWN_ERRORS/compile_errors"
pages: [1, 1]
content_type: "error_record"
---

# 1.1 [VRFC 10-3202] cannot read from 'out' object (reading an output port in VHDL-93)

**Stage:** compile (xvhdl) · **Severity:** error · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message**

```text
ERROR: [VRFC 10-3202] cannot read from 'out' object 'q' ; use 'buffer' or 'inout' [s01.vhd:16]
ERROR: [VRFC 10-3782] unit 'rtl' ignored due to previous errors [s01.vhd:8]
```

**Cause.** VHDL-93 does not allow a port of mode `out` to be read. `xvhdl` compiles as VHDL-93 unless it is given `-2008`. The same file compiles without error with `xvhdl -2008`.

```vhdl
q   <= d;        -- inside a clocked process
q_n <= not q;    -- reads the out port q: error in VHDL-93
```

**Fix.** Keep an internal signal, read that, and drive the port from it. Do not follow the message's advice to use `buffer` or `inout`.

```vhdl
signal q_i : std_logic;
...
q_i <= d;        -- inside the clocked process
q   <= q_i;
q_n <= not q_i;
```

**In the examples.** Both designs do this: `s_axis_tready_i` and `m_axis_tvalid_i` in `data/examples/demapper/src/llr_demap16.vhd:22-23, 85-86`, and `m_axis_tvalid_i` in `data/examples/timing recovery/src/timing_recovery.vhd:91, 108-109`.
