---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/simulation_ends_without_verdict"
section_number: "3.6"
title: "Simulation ends with neither PASSED nor FAILED, exit code 0 (run time too short)"
node_type: "section"
parent_id: "KNOWN_ERRORS/testbench_and_test_vector_errors"
pages: [1, 1]
content_type: "error_record"
---

# 3.6 Simulation ends with neither PASSED nor FAILED, exit code 0 (run time too short)

**Stage:** run time (xsim batch) · **Severity:** silent · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message.** None. The log simply ends, and `xsim` returns exit code 0.

```text
## run 10us
## quit
```

**Cause.** The batch script runs for a fixed time, and the testbench needs longer. The demapper's `work_proj/xsim_run.tcl` has `run 10us`; timing recovery has `run 10600ns` for a testbench that finishes at 8156 ns.

**Fix.**

- Judge a run by the `SIMULATION PASSED` line. A log without it is a failure, whatever the exit code.
- Size the run from the vectors: (rows + drain cycles) × clock period, plus a margin. Or use `run -all`; both example testbenches stop their clock with `done <= true`, so the simulation ends by itself.
- Keep the vectors short enough for the run time. `gen_test_vectors.m:28` caps them: `assert(N < 900, 'too many rows')`.
