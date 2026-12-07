# agent/nodes/examples/example_files.py — load the files of the chosen examples (plain Python)
#
# The last step of the examples lane. Of each example the spec is loaded, and the part the
# request is for (the query analyzer's "target"; the parts are retrieval.example_library.PARTS):
#   rtl           the design (HDL outside tb/)
#   testbench     the testbench (HDL inside tb/)
#   test_vectors  the MATLAB code that makes the test vectors
#   other         the whole example: spec, design, constraints, scripts, testbench
# The parts not asked for are left out: an example's testbench, constraints and scripts are
# nearly half its text, and nothing to write synthesizable code from.

PART_FOR = {"rtl": "design", "testbench": "testbench", "test_vectors": "test_vectors"}   # other: no part, all of it


def run(state, llm, library):
    part = PART_FOR.get(state.get("target"))
    return {"examples": [file for example_id in state["example_ids"] for file in library.read(example_id, part)]}
