# retrieval — navigation API over the knowledge base (vectorless)

Reads the knowledge base stored in `fpga_knowledge/` and never writes to it.
Lookups are by node id, parent/child links and titles. `retrieval` imports
`fpga_knowledge`, never `ingestion`.

```python
from retrieval import (get_document_tree, get_top_level_sections, get_children, get_parent,
                       get_section, get_section_content, search_sections_by_title,
                       get_section_with_context)

get_top_level_sections("IEEE_1076_2000")            # level-1 nodes, flat, with child_count (the outline an LLM reads first)
get_section("IEEE_1076_2000/clause_1_1_1")          # dict: title, number, pages, parent_id, child_ids, …
get_section_content("IEEE_1076_2000/clause_1_1_1")  # the Markdown body (original text)
get_section_with_context("IEEE_1076_2000/clause_1_1_1")
#   -> {"section", "pages", "breadcrumbs", "content", "summary", "parent", "children"}
search_sections_by_title("entity declarations")     # ranked by title/number match; exact "1.1" first
```

Node ids are `<document_id>/<local_id>`, so a single id identifies its document.
`TreeRetriever(root)` offers the same methods bound to another output directory.
All results are plain dicts, ready to return from an agent tool.

## Code examples

The examples collection (`fpga_knowledge/data/examples/`) is not a tree: it holds one
raw project folder per example. `ExampleLibrary` reads it.

```python
from retrieval import ExampleLibrary

library = ExampleLibrary()                 # KB_EXAMPLES_DIR; ExampleLibrary(root) for another folder
library.example_ids()                      # ["demapper", "timing recovery"]: folders with at least one source file
library.card("demapper")                   # {"id", "entity", "description", "files", "group"}: what it is, from spec.json
library.read("demapper")                   # [{"example", "file", "text"}, …]: spec.json, then src, constraints, scripts, tb
library.read("demapper", "design")         # one part of it: spec.json and the design (HDL files outside tb/)
library.read("demapper", "testbench")      # spec.json and the testbench (HDL files in tb/)
library.read("demapper", "test_vectors")   # spec.json and the MATLAB code that makes the test vectors (.m files)
library.groups()                           # {name: what the group holds}, from catalog.json
```

Source files are `.vhd .vhdl .v .sv .xdc .tcl .m`. Folders of tool output and old
versions (`work_proj`, `impl_out`, `history`, and any folder starting with a dot)
are never read. An example longer than 40,000 characters is cut there.

`catalog.json`, beside the example folders, is optional: `{"groups": {name: what it holds},
"examples": {id: {"entity", "description", "files", "group"}}}`. An example it lists takes
its card from there; any other is read from its folder and is in the group `unsorted`. The
agent's example navigator chooses among the groups once the collection is too large for
one list. No script writes the catalog yet.
