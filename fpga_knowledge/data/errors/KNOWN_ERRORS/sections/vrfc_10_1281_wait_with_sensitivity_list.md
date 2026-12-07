---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/vrfc_10_1281_wait_with_sensitivity_list"
section_number: "1.5"
title: "[VRFC 10-1281] process cannot have both a wait statement and a sensitivity list"
node_type: "section"
parent_id: "KNOWN_ERRORS/compile_errors"
pages: [1, 1]
content_type: "error_record"
---

# 1.5 [VRFC 10-1281] process cannot have both a wait statement and a sensitivity list

**Stage:** compile (xvhdl) · **Severity:** error · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message**

```text
ERROR: [VRFC 10-1281] process cannot have both a wait statement and a sensitivity list [s18.vhd:12]
```

**Cause.** A language rule: a process with a sensitivity list already waits on those signals, so it may not contain a `wait` statement.

```vhdl
process(clk)
begin
  wait until rising_edge(clk);   -- not allowed here
  q <= '1';
end process;
```

**Fix.** Pick one form per process.

```vhdl
-- RTL: sensitivity list, no wait
process(clk)
begin
  if rising_edge(clk) then
    q <= '1';
  end if;
end process;

-- testbench: no sensitivity list, wait statements
stimulus : process
begin
  wait until rising_edge(clk);
  ...
  wait;
end process;
```

**In the examples.** Every RTL process is `process(aclk)`; the testbench process is `stimulus : process` with `wait until rising_edge(aclk);`.
