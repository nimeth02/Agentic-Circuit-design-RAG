---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/project_1_486_black_box"
section_number: "5.5"
title: "[Project 1-486] Could not resolve non-primitive black box cell / [DRC INBB-3] Black Box Instances"
node_type: "section"
parent_id: "KNOWN_ERRORS/vivado_synthesis_messages"
pages: [1, 1]
content_type: "error_record"
---

# 5.5 [Project 1-486] Could not resolve non-primitive black box cell / [DRC INBB-3] Black Box Instances

**Stage:** synthesis, then opt_design · **Severity:** CRITICAL WARNING, then ERROR · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message**

```text
synth_design ("completed successfully"):
INFO: [Synth 8-637] synthesizing blackbox instance 'u_sub' of component 'sub' [v13.vhd:13]
CRITICAL WARNING: [Project 1-486] Could not resolve non-primitive black box cell 'sub' instantiated as 'u_sub' [v13.vhd:13]

opt_design:
ERROR: [DRC INBB-3] Black Box Instances: Cell 'u_sub' of type 'sub' has undefined contents and is considered a black box.  The contents of this cell must be defined for opt_design to complete successfully.
ERROR: [Vivado_Tcl 4-78] Error(s) found during DRC. Opt_design not run.
```

**Cause.** A component is instantiated, but the file with its entity was not read, or the entity has a different name from the component.

**Fix.** Add a `read_vhdl` for every source file of the design. Instantiating with `entity work.sub` in place of a component declaration turns the missing file into an immediate error (1.9).
