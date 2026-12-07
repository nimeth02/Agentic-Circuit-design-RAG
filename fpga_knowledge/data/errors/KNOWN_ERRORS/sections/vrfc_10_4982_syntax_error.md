---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/vrfc_10_4982_syntax_error"
section_number: "1.7"
title: "[VRFC 10-4982] syntax error near '<word>' (reported one line after the mistake)"
node_type: "section"
parent_id: "KNOWN_ERRORS/compile_errors"
pages: [1, 1]
content_type: "error_record"
---

# 1.7 [VRFC 10-4982] syntax error near '<word>' (reported one line after the mistake)

**Stage:** compile (xvhdl) · **Severity:** error · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message**

```text
ERROR: [VRFC 10-4982] syntax error near 'end' [s19.vhd:14]
```

**Cause.** The mistake is on line 13, a missing semicolon. The parser reports the place where it gave up, which is the next word.

```vhdl
if rising_edge(clk) then
  q <= d             -- line 13: no semicolon
end if;              -- line 14: reported here
```

**Fix.** Look at the end of the statement before the reported line. The usual causes: a missing `;`, a missing `then` or `is`, `end if` where `end process` belongs, and `else if` written for `elsif` (which then needs one more `end if`).

`syntax error near 'when'` is usually a `when … else` inside brackets or passed to a function: see 1.4.
