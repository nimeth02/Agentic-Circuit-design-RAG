---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/vrfc_10_3801_assignment_symbol"
section_number: "1.6"
title: "[VRFC 10-3801] use <= to assign to signal / [VRFC 10-3800] use := to assign to variable"
node_type: "section"
parent_id: "KNOWN_ERRORS/compile_errors"
pages: [1, 1]
content_type: "error_record"
---

# 1.6 [VRFC 10-3801] use <= to assign to signal / [VRFC 10-3800] use := to assign to variable

**Stage:** compile (xvhdl) · **Severity:** error · **Source:** reproduced with Vivado 2020.1 on 2026-11-18; the register case with xvhdl, VHDL-93, on 2026-12-01, in a Hardware Agent run (Task 4, viterbi_decoder); the fixes compile with 0 errors

**Message**

```text
ERROR: [VRFC 10-3801] use <= to assign to signal 'r' [s20.vhd:15]
ERROR: [VRFC 10-3800] use := to assign to variable 'v' [s20.vhd:16]
```

**Cause.** The assignment symbol does not match the kind of object.

**Fix.** `<=` for signals, `:=` for variables. They also behave differently: a signal takes its new value after the process suspends, a variable at once.

**When changing the symbol is not enough.** The object is a signal, but the code uses it like a variable:

```vhdl
trace := "0000";      -- ERROR: [VRFC 10-3801] use <= to assign to signal 'trace'
```

Decide which one it should be.

- **Fix a: it is a register.** Write `trace <= "0000";`. The new value is visible only on the next clock tick.
- **Fix b: the value is needed again in the same clock tick** (a loop that updates it step by step). Declare a variable in the process, work on the variable, and copy it to the signal once at the end.

```vhdl
process (clk)
  variable trace_v : std_logic_vector(3 downto 0);
begin
  if rising_edge(clk) then
    trace_v := "0000";
    trace_v(0) := sel;
    trace <= trace_v;          -- one signal assignment, at the end
  end if;
end process;
```

**Not a fix.** Renaming the signal, or changing `:=` to `<=` inside a loop that reads the value back in the same tick: that compiles and gives wrong numbers, because every read in the loop sees the value from before the clock edge.

**In the examples.** `p_loop` in `data/examples/timing recovery/src/timing_recovery.vhd:313-359` uses variables (`eta_next`, `acc_next`) for values needed within the same clock edge and signals (`eta_r`, `acc_r`) for the registers.
