---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/constraints_implementation_and_timing"
section_number: "6"
title: "Constraints, implementation and timing"
node_type: "chapter"
pages: [1, 1]
content_type: "error_record"
---

# 6 Constraints, implementation and timing

Messages from reading the XDC file, `place_design`, `route_design`, the timing report and `write_bitstream`, for the part the examples target (xc7z020clg400-1).

The examples run a non-project Tcl script. In that flow a timing failure is not an error: the script finishes normally, and only the timing report says so (6.3).
