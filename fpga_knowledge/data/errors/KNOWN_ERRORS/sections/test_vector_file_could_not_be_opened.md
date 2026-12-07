---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/test_vector_file_could_not_be_opened"
section_number: "3.2"
title: "ERROR: File could not be opened / \"cannot open test_vectors_in.csv\" (vectors not in the simulator's working directory)"
node_type: "section"
parent_id: "KNOWN_ERRORS/testbench_and_test_vector_errors"
pages: [1, 1]
content_type: "error_record"
---

# 3.2 ERROR: File could not be opened / "cannot open test_vectors_in.csv" (vectors not in the simulator's working directory)

**Stage:** run time (xsim) · **Severity:** error · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message**

```text
A file opened in its declaration:
ERROR: File missing_vectors.csv could not be opened
on HDL file s09.vhd line 7
ERROR: [Simtcl 6-50] Simulation engine failed to start: The Simulation shut down unexpectedly during initialization.

A file opened with file_open(status, …): no tool message, status = name_error.
The example testbenches then report:
Error: cannot open test_vectors_in.csv / test_vectors_out.csv
Note: SIMULATION FAILED
```

**Cause.** A relative file name is looked up in the directory `xsim` runs in. In the examples that is `work_proj/`, not the project folder that holds the CSV files.

**Fix.** Copy the CSV files into the simulator's working directory before running; both examples have copies in `work_proj/`. Always open with a status and check it.

```vhdl
file_open(fin,  in_file,  "test_vectors_in.csv",  read_mode);        -- llr_demap16_tb.vhd:88-92
file_open(fout, out_file, "test_vectors_out.csv", read_mode);
if fin /= open_ok or fout /= open_ok then
  report "cannot open test_vectors_in.csv / test_vectors_out.csv" severity error;
  errors := errors + 1;
```
