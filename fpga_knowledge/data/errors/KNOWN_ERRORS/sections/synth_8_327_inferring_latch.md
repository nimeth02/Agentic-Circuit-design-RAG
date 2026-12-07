---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/synth_8_327_inferring_latch"
section_number: "5.1"
title: "[Synth 8-327] inferring latch for variable (signal not assigned on every path)"
node_type: "section"
parent_id: "KNOWN_ERRORS/vivado_synthesis_messages"
pages: [1, 1]
content_type: "error_record"
---

# 5.1 [Synth 8-327] inferring latch for variable (signal not assigned on every path)

**Stage:** synthesis (synth_design) · **Severity:** WARNING · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message**

```text
WARNING: [Synth 8-327] inferring latch for variable 'q_reg' [v01.vhd:13]
```

**Cause.** In a combinational process the signal is not assigned on every path, so it has to remember its value.

```vhdl
process(sel, d)
begin
  if sel = '1' then
    q <= d;
  end if;              -- no else: q keeps its value, which is a latch
end process;
```

**Fix.** Give the signal a default at the top of the process, or add the `else`, or make the process clocked if a register was meant.

```vhdl
process(sel, d)
begin
  q <= (others => '0');
  if sel = '1' then
    q <= d;
  end if;
end process;
```

**Check.** The specification says "No inferred latches allowed". Search the synthesis log for `Synth 8-327`, and check that `Register as Latch` is 0 in `impl_out/utilization.rpt`.

**In the examples.** Both designs use only clocked processes and concurrent assignments, so no latch can be inferred.
