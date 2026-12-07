---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/xsim_43_3225_cannot_find_design_unit"
section_number: "2.2"
title: "[XSIM 43-3225] Cannot find design unit / snapshot does not exist (fallout of an earlier compile error)"
node_type: "section"
parent_id: "KNOWN_ERRORS/elaboration_and_runtime_errors"
pages: [1, 1]
content_type: "error_record"
---

# 2.2 [XSIM 43-3225] Cannot find design unit / snapshot does not exist (fallout of an earlier compile error)

**Stage:** elaboration (xelab), then xsim · **Severity:** error · **Source:** hit on 2026-11-18 while building this collection, Vivado 2020.1

**Message**

```text
ERROR: [XSIM 43-3225] Cannot find design unit work.s05_tb in library work located at xsim.dir/work.
ERROR: Please check the snapshot name which is created during 'xelab',the current snapshot name "xsim.dir/s05/xsimk.exe" does not exist
```

**Cause.** Most often the testbench did not compile, so it is not in the library, and the script ran `xelab` and `xsim` anyway. Here the real error was 1.8, three steps earlier. The other cause is a top name given to `xelab` that is not the testbench's entity name.

**Fix.** Read the `xvhdl` output first; the real error is its first `ERROR` line. Stop the script at the first step that fails: `xvhdl` and `xelab` return exit code 1 on error.
