---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/textio_read_integer_out_of_range"
section_number: "3.1"
title: "TEXTIO function READ: integer value is out of range (CSV value above 2147483647)"
node_type: "section"
parent_id: "KNOWN_ERRORS/testbench_and_test_vector_errors"
pages: [1, 1]
content_type: "error_record"
---

# 3.1 TEXTIO function READ: integer value is out of range (CSV value above 2147483647)

**Stage:** run time (xsim) · **Severity:** error, simulation continues · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message**

```text
Error: TEXTIO function READ: integer value is out of range
```

The simulation does not stop, and the variable keeps its old value. With the three-argument form `read(l, v, ok)` there is no message at all; `ok` is false.

**Cause.** A VHDL `integer` is 32 bits signed. A 32-bit bus written as unsigned decimal goes up to 4294967295.

**In the examples.** `data/examples/demapper/test_vectors_in.csv`: the `s_axis_tdata` column reaches 4294967136, and the row for cycle 8 holds 4027514960.

**Fix.** Read wide columns digit by digit into an `unsigned`.

```vhdl
procedure read_wide(l : inout line; v : out std_logic_vector) is     -- llr_demap16_tb.vhd:72-86
  variable c   : character;
  variable ok  : boolean;
  variable acc : unsigned(v'length - 1 downto 0) := (others => '0');
begin
  loop
    read(l, c, ok);
    exit when not ok or c /= ' ';
  end loop;
  while ok and c >= '0' and c <= '9' loop
    acc := resize(acc * 10, acc'length) + to_unsigned(character'pos(c) - character'pos('0'), acc'length);
    read(l, c, ok);
  end loop;
  v := std_logic_vector(acc);
end procedure;
```
