---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/place_30_58_io_placement_infeasible"
section_number: "6.2"
title: "[Place 30-58] IO placement is infeasible (a block with more port bits than the package has pins)"
node_type: "section"
parent_id: "KNOWN_ERRORS/constraints_implementation_and_timing"
pages: [1, 1]
content_type: "error_record"
---

# 6.2 [Place 30-58] IO placement is infeasible (a block with more port bits than the package has pins)

**Stage:** place_design · **Severity:** ERROR · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message**

```text
ERROR: [Place 30-58] IO placement is infeasible. Number of unplaced terminals (200) is greater than number of available sites (125).
ERROR: [Place 30-374] IO placer failed to find a solution
ERROR: [Place 30-99] Placer failed with error: 'IO Clock Placer failed'
ERROR: [Common 17-69] Command failed: Placer could not place all instances
```

**Cause.** Plain `synth_design` treats the block as a complete chip and puts an I/O buffer on every port bit. The xc7z020clg400 package has 125 user I/O pins.

**In the examples.** Both are synthesized this way and fit: `Bonded IOB` is 62 of 125 for the demapper and 61 of 125 for timing recovery. A block with wider buses does not.

**Fix.** Synthesize a block that is not the top level of a chip out of context. The same 200-bit design then places without error.

```tcl
synth_design -top <entity> -part xc7z020clg400-1 -mode out_of_context
```
