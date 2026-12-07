---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/synth_8_439_top_not_found"
section_number: "5.4"
title: "[Synth 8-439] module not found (wrong -top)"
node_type: "section"
parent_id: "KNOWN_ERRORS/vivado_synthesis_messages"
pages: [1, 1]
content_type: "error_record"
---

# 5.4 [Synth 8-439] module not found (wrong -top)

**Stage:** synthesis (synth_design) · **Severity:** ERROR · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message**

```text
ERROR: [Synth 8-439] module 'nosuch_top' not found
ERROR: [Common 17-69] Command failed: Vivado Synthesis failed
```

**Cause.** The name after `-top` is not an entity in the files that were read: a spelling mistake, the testbench name, or a source file that was never read.

**Fix.** `-top` is the entity name of the design.

```tcl
read_vhdl {src/llr_demap16.vhd}
synth_design -top llr_demap16 -part xc7z020clg400-1
```
