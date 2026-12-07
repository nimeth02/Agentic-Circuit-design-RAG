---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/vrfc_10_2989_not_declared"
section_number: "1.2"
title: "[VRFC 10-2989] '<name>' is not declared (missing use clause or undeclared signal)"
node_type: "section"
parent_id: "KNOWN_ERRORS/compile_errors"
pages: [1, 1]
content_type: "error_record"
---

# 1.2 [VRFC 10-2989] '<name>' is not declared (missing use clause or undeclared signal)

**Stage:** compile (xvhdl) · **Severity:** error · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message**

```text
ERROR: [VRFC 10-2989] 'unsigned' is not declared [s02.vhd:9]
ERROR: [VRFC 10-2989] 'cnt' is not declared [s02.vhd:14]
ERROR: [VRFC 10-2989] 'valid_q' is not declared [s02.vhd:15]
ERROR: [VRFC 10-3559] near 'std_logic_vector' ; type conversion expression type cannot be determined uniquely [s02.vhd:18]
```

**Cause.** Two different mistakes give the same code.

- `'unsigned' is not declared` (also `signed`, `to_unsigned`, `to_signed`, `resize`, `shift_right`): the file has no `use ieee.numeric_std.all;`. The signal declared with that type then fails as well, which is why `'cnt' is not declared` follows.
- `'valid_q' is not declared`: the signal is used but was never declared, or its name is misspelled.

**Fix.** Start every file that does arithmetic with these three lines, and declare every signal in the architecture's declarative part.

```vhdl
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
```

Fix the first error and compile again before reading the others.
