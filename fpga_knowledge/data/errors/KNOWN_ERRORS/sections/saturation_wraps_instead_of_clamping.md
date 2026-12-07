---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/saturation_wraps_instead_of_clamping"
section_number: "4.1"
title: "Saturation wraps instead of clamping (observed: demapper, 2026-10-30)"
node_type: "section"
parent_id: "KNOWN_ERRORS/wrong_numbers_arithmetic_and_handshake"
pages: [1, 1]
content_type: "error_record"
---

# 4.1 Saturation wraps instead of clamping (observed: demapper, 2026-10-30)

**Stage:** run time (testbench) · **Severity:** functional error · **Source:** observed in the demapper run of 2026-10-30; logs `data/examples/demapper/work_proj/xsim_26652.backup.log` and `xsim_26660.backup.log`

**Message**

```text
Error: beat 3 (input cycle 13): m_axis_tdata expected hi=2015 lo=772 got hi=3892 lo=772
Error: beat 7 (input cycle 17): m_axis_tdata expected hi=2015 lo=1040 got hi=3120 lo=1040
Error: beat 8 (input cycle 20): m_axis_tdata expected hi=2015 lo=2015 got hi=2015 lo=3575
Note: SIMULATION FAILED
```

Both failed runs, at 11:54 and 11:58, list the same 14 mismatches. The run at 12:03 passed.

**Reading the numbers.** `hi` and `lo` are the two 12-bit halves of `m_axis_tdata`; each half holds two 6-bit LLRs.

| Printed | As two 6-bit fields | Meaning |
|---|---|---|
| expected 2015 | 31, 31 | both saturated at +31 |
| got 3120 | 48, 48 | not clamped |
| got 3892 | 60, 52 | not clamped |
| got 3575 | 55, 55 | not clamped |

Every wrong field was expected at +31 and came back as 32 to 63: the low 6 bits of the value before saturation. Read as a signed 6-bit LLR, 48 is −16, so a confident bit changes sign.

**Cause.** The result was narrowed to 6 bits without a working clamp. The failing RTL was not kept, so the exact line is inferred from this pattern. Narrowing a 16-bit signed value of 48 to 6 bits, checked in xsim 2020.1:

| Code | Result |
|---|---|
| `x(5 downto 0)` | −16 |
| `resize(x, 6)` | 16; `resize` keeps the sign bit and the low bits, it does not saturate |
| `to_signed(48, 6)` | −16, with `Warning: "NUMERIC_STD.TO_SIGNED: vector truncated"` from xelab |

The logged values (48 stays 48 in the field) match the first and third rows, not `resize`.

**Fix.** Compare at full width, then narrow.

```vhdl
if q_mmsb_res_s7 > 31 then                 -- llr_demap16.vhd:163-169
  b3_s8 <= to_signed(31, 6);
elsif q_mmsb_res_s7 < -32 then
  b3_s8 <= to_signed(-32, 6);
else
  b3_s8 <= resize(q_mmsb_res_s7, 6);
end if;
```

`timing_recovery.vhd:93-102` has the same thing as a function, `sat12`.
