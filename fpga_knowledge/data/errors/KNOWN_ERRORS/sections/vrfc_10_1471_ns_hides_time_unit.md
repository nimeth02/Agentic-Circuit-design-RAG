---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/vrfc_10_1471_ns_hides_time_unit"
section_number: "1.8"
title: "[VRFC 10-1471] type error near ns ; expected type time (an object named ns hides the time unit)"
node_type: "section"
parent_id: "KNOWN_ERRORS/compile_errors"
pages: [1, 1]
content_type: "error_record"
---

# 1.8 [VRFC 10-1471] type error near ns ; expected type time (an object named ns hides the time unit)

**Stage:** compile (xvhdl) · **Severity:** error · **Source:** hit on 2026-11-18 while writing a testbench for this collection, then reproduced with Vivado 2020.1

**Message**

```text
ERROR: [VRFC 10-1471] type error near ns ; current type unsigned; expected type time [t22.vhd:14]
ERROR: [VRFC 10-1227] physical unit does not denote a physical type [t22.vhd:14]
```

**Cause.** A signal, variable or port is named `ns`. Inside its scope the name hides the time unit, so the `ns` in `wait for 5 ns;` is read as that signal.

```vhdl
signal ns : unsigned(7 downto 0);   -- the noise scale
...
wait for 5 ns;                      -- error: ns is the signal here
```

**Fix.** Never name an object after a time unit: `fs`, `ps`, `ns`, `us`, `ms`, `sec`, `min`, `hr`.

**In the examples.** The demapper specification calls the noise scale `ns`. The RTL names it `ns_s1`, `ns_s2`, `ns_s3`, which is safe.
