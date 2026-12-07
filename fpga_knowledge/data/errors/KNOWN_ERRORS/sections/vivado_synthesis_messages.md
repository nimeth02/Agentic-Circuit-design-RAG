---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/vivado_synthesis_messages"
section_number: "5"
title: "Vivado synthesis messages (synth_design)"
node_type: "chapter"
pages: [1, 1]
content_type: "error_record"
---

# 5 Vivado synthesis messages (synth_design)

Messages from `synth_design` in the non-project Tcl flow the examples use (`scripts/synth_impl.tcl`).

A WARNING or CRITICAL WARNING does not stop the run, and `synth_design` still prints `completed successfully`. Several mistakes give no message at all (5.6, 5.7), so check the log and the utilization report, not the exit code.
