---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/synth_8_614_sensitivity_list"
section_number: "5.3"
title: "[Synth 8-614] signal is read in the process but is not in the sensitivity list"
node_type: "section"
parent_id: "KNOWN_ERRORS/vivado_synthesis_messages"
pages: [1, 1]
content_type: "error_record"
---

# 5.3 [Synth 8-614] signal is read in the process but is not in the sensitivity list

**Stage:** synthesis (synth_design) · **Severity:** WARNING · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message**

```text
WARNING: [Synth 8-614] signal 'b' is read in the process but is not in the sensitivity list [v03.vhd:10]
```

**Cause.**

```vhdl
process(a)          -- b is missing
begin
  y <= a and b;
end process;
```

**Why it matters.** Synthesis builds the AND gate as if `b` were listed. Simulation re-evaluates the process only when `a` changes. The hardware and the simulation then disagree, and the simulation is the one that is wrong.

**Fix.** List every signal the process reads, or write `process(all)` in VHDL-2008 (1.4), or use a concurrent assignment: `y <= a and b;`.
