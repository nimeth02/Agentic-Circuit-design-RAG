---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/testbench_and_test_vector_errors"
section_number: "3"
title: "Testbench and test-vector errors"
node_type: "chapter"
pages: [1, 1]
content_type: "error_record"
---

# 3 Testbench and test-vector errors

Errors in how a testbench reads its CSV vectors and compares the design's output with the golden model. The design itself may be correct.

The example testbenches read `test_vectors_in.csv` and `test_vectors_out.csv`, written by a MATLAB model, and end with `SIMULATION PASSED` or `SIMULATION FAILED`.
