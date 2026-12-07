---
document_id: "KNOWN_ERRORS"
node_id: "KNOWN_ERRORS/no_input_delay_no_output_delay"
section_number: "6.4"
title: "no_input_delay / no_output_delay: WNS covers register-to-register paths only"
node_type: "section"
parent_id: "KNOWN_ERRORS/constraints_implementation_and_timing"
pages: [1, 1]
content_type: "error_record"
---

# 6.4 no_input_delay / no_output_delay: WNS covers register-to-register paths only

**Stage:** timing report (check_timing) · **Severity:** reported as HIGH, the run continues · **Source:** observed in both examples' `impl_out/timing_summary.rpt`

**Message.** From the demapper's report:

```text
5. checking no_input_delay (35)
 There are 35 input ports with no input delay specified. (HIGH)
6. checking no_output_delay (26)
 There are 26 ports with no output delay specified. (HIGH)
```

Timing recovery has 26 and 33.

**Cause.** The XDC holds a `create_clock` and nothing else.

**Why it matters.** Paths that start at an input port or end at an output port are not timed, so the WNS figure describes the paths between registers only. In the demapper `s_axis_tready` is combinational from `m_axis_tready` (`llr_demap16.vhd:80-81`); that path runs from port to port and is not part of the 4.186 ns.

**Fix.** For a block measured on its own, report the WNS as internal timing. For a real top level, constrain the ports:

```tcl
set_input_delay  -clock aclk <ns> [get_ports {s_axis_tvalid s_axis_tdata[*] m_axis_tready}]
set_output_delay -clock aclk <ns> [get_ports {s_axis_tready m_axis_tvalid m_axis_tdata[*]}]
```

The specification's "No ignored timing constraints" is a different check: it is about constraints that were written and then not applied (6.1).
