---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/unreset_register_stays_x"
section_number: "2.5"
title: "Register that is never reset stays 'X', with no warning"
node_type: "section"
parent_id: "KNOWN_ERRORS/elaboration_and_runtime_errors"
pages: [1, 1]
content_type: "error_record"
---

# 2.5 Register that is never reset stays 'X', with no warning

**Stage:** run time (xsim) · **Severity:** silent · **Source:** reproduced with Vivado 2020.1 on 2026-11-18

**Message.** None. Checked in xsim 2020.1:

```text
signal acc : unsigned(7 downto 0);     -- no initial value, no reset
acc <= acc + 1;                        -- every clock
-> acc(0) after 3 clocks = 'X'

signal a : unsigned(7 downto 0);       -- all 'U'
to_integer(a)  -> 0                    -- no warning printed
a < 5          -> evaluated            -- no warning printed
```

xsim 2020.1 did not print the `numeric_std` "metavalue detected" warnings in this run.

**Cause.** A register that feeds back on itself (accumulator, counter, NCO phase, loop filter) starts as `'U'`. `'U' + 1` is `'X'`, and `'X'` plus anything stays `'X'`, so it never recovers.

**Symptom.** Outputs are `'X'` or `'U'` in the waveform, or the testbench reports mismatches from the first beat on.

**Fix.** Reset every register that feeds back on itself, and every valid or control bit. Data registers that are only overwritten need no reset.

**In the examples.** `timing_recovery.vhd:320-327` resets `eta_r`, `acc_r`, `v_r`, `yprev_i_r`, `yprev_q_r`, `strobe_s2` and `mu_s2`. `llr_demap16.vhd:93-94` resets only `valid_pipe`; its data registers are not reset.
