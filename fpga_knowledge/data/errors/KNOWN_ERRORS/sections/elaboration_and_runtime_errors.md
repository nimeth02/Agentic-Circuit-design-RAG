---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/elaboration_and_runtime_errors"
section_number: "2"
title: "Elaboration and run-time errors (xelab, xsim)"
node_type: "chapter"
pages: [1, 1]
content_type: "error_record"
---

# 2 Elaboration and run-time errors (xelab, xsim)

Errors that appear after the files compiled: while `xelab` links the design, or while `xsim` runs it.

Two things to know about xsim 2020.1. It keeps running after most run-time errors, so a later `SIMULATION FAILED` may be fallout. And it stays silent about several things other simulators warn about (2.5, 2.7).
