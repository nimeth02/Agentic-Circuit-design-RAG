---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/vrfc_10_1449_vhdl_2008_construct"
section_number: "1.4"
title: "[VRFC 10-1449] this construct is only supported in VHDL 1076-2008 / [VRFC 10-4982] syntax error near 'when' (when … else inside a process or an expression)"
node_type: "section"
parent_id: "KNOWN_ERRORS/compile_errors"
pages: [1, 1]
content_type: "error_record"
---

# 1.4 [VRFC 10-1449] this construct is only supported in VHDL 1076-2008 / [VRFC 10-4982] syntax error near 'when' (when … else inside a process or an expression)

**Stage:** compile (xvhdl) · **Severity:** error · **Source:** reproduced with Vivado 2020.1 on 2026-11-18; the `[VRFC 10-4982]` form with xvhdl, VHDL-93, on 2026-12-01, in a Hardware Agent run (Task 4, viterbi_decoder); the fixes compile with 0 errors

**Message**

```text
ERROR: [VRFC 10-1449] this construct is only supported in VHDL 1076-2008 [s04.vhd:10]
ERROR: [VRFC 10-1449] this construct is only supported in VHDL 1076-2008 [s04.vhd:12]
```

**Cause.** The file uses VHDL-2008 and was compiled as VHDL-93, the default.

```vhdl
process(all)                         -- line 10: VHDL-2008
begin
  y <= a when sel = '1' else b;      -- line 12: conditional assignment inside a process, VHDL-2008
end process;
```

**Fix.** Write it in VHDL-93: list the signals the process reads in its sensitivity list, and use `if … else` in place of `when … else`. When the edition is fixed, this is the only fix: in the Hardware Agent the spec's `vhdl_version` sets the edition, and the code writer cannot change the compile flag.

```vhdl
process(a, b, sel)                   -- VHDL-93: the signals read, in place of (all)

-- inside a process, VHDL-93: `when ... else` is not allowed here
pm <= a when sel = '0' else b;                       -- VRFC 10-1449
if sel = '0' then pm <= a; else pm <= b; end if;     -- fix
```

Only if the edition may change: compile with the 2008 flag. The same file then compiles without error.

```text
xvhdl -2008 file.vhd
read_vhdl -vhdl2008 file.vhd         (Vivado Tcl)
```

**Second form, another message.** `when … else` inside brackets or as a function argument:

```text
ERROR: [VRFC 10-4982] syntax error near 'when' [d.vhd:20]
```

```vhdl
bit_v := std_logic('0' when (n mod 2) = 0 else '1');            -- VRFC 10-4982
if (n mod 2) = 0 then bit_v := '0'; else bit_v := '1'; end if;  -- fix
```

`when … else` is not an expression in VHDL-93 or VHDL-2008, so it cannot be written inside brackets or passed to a function, and the 2008 flag does not help. The fix is the same `if … else`.

**Not an error.** `x <= a when c else b;` as a concurrent statement, outside every process, is legal VHDL-93 and needs no change.

**In the examples.** `spec.json` carries `vhdl_version`: `"2008"` for the demapper, `"93"` for timing recovery. The demapper's `scripts/synth_impl.tcl` reads the file with plain `read_vhdl`, so as VHDL-93; that works only because `llr_demap16.vhd` uses no 2008 construct.
