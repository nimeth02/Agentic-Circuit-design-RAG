---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/textio_read_non_integer_commas"
section_number: "3.3"
title: "TEXTIO function READ: read a non-integer / line is empty (commas, CR or a blank line in the CSV)"
node_type: "section"
parent_id: "KNOWN_ERRORS/testbench_and_test_vector_errors"
pages: [1, 1]
content_type: "error_record"
---

# 3.3 TEXTIO function READ: read a non-integer / line is empty (commas, CR or a blank line in the CSV)

**Stage:** run time (xsim) · **Severity:** error or warning, simulation continues · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message**

```text
Error: TEXTIO function READ: read a non-integer, a integer is expected
Warning: TEXTIO function READ: line is empty
```

After either one the simulation continues and the variable keeps its previous value, so the testbench goes on comparing stale numbers.

**Cause.** `read(l, int)` skips blanks, not commas, so the second column of `1,2` fails. Files written on Windows end each line with a carriage return. A blank last line gives `line is empty`.

**Fix.** Turn commas and carriage returns into blanks before reading, and skip the header row with one `readline`.

```vhdl
procedure commas_to_blanks(l : inout line) is                         -- llr_demap16_tb.vhd:64-71
begin
  for i in l.all'range loop
    if l.all(i) = ',' or l.all(i) = CR then
      l.all(i) := ' ';
    end if;
  end loop;
end procedure;
```
