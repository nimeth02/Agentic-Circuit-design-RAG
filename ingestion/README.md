# ingestion — PDF → hierarchical engineering knowledge base

Turns a technical PDF (IEEE standard, Vivado user guide, coding standard …) into
a navigable tree of sections with the **original text preserved**, ready for
vectorless retrieval by the hardware-engineering agents. Everything runs
locally; nothing is sent anywhere.

All code that *builds* the knowledge base lives in this folder. The knowledge
base itself — the stored data, its models and storage — is `fpga_knowledge/`,
and the code that reads it is `retrieval/` (see their READMEs). `ingestion`
imports `fpga_knowledge`, never the other way round.

```
ingestion/
├── pipeline.py       one PDF in, one processed document out
├── processors/       pdf_parser → heading_extractor → hierarchy_builder → content_extractor → summary_generator
├── validation/       checks and report.json
├── scripts/          command line entry point (python -m ingestion)
├── input/            metadata sidecars (*.meta.json)
└── tests/
```

Output:

```
fpga_knowledge/data/output/<document_id>/
├── tree.json         hierarchy: nodes with id, title, number, type, parent, children, pages
├── metadata.json     document metadata (from the PDF + your sidecar; nothing guessed)
├── report.json       processing report: counts, checks, warnings
├── sections/*.md     ONE file per node: verbatim extracted text + page markers
└── summaries/*.md    optional LLM summaries, stored apart and tagged as generated
```

## Install

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt        # docling, pymupdf, pydantic, pydantic-settings, pytest, …
```

Docling downloads its layout/table models from Hugging Face on first use (models
only — the PDF never leaves the machine). CPU is fine: ~8 min for 300 pages; later
runs on the same file reuse the cached parse (`data/output/_cache/`) and take seconds.

## Run

```powershell
# from the repo root
python -m ingestion process "skill references\VHDL\VHDLref 93.pdf" `
       --metadata ingestion\input\ieee_1076_2000.meta.json

python -m ingestion show IEEE_1076_2000               # print the hierarchy
python -m ingestion summarize IEEE_1076_2000          # optional, local LLM only
python -m ingestion summarize AMD_UG901 --top-level   # only the chapter-level sections
python -m pytest ingestion/tests fpga_knowledge/tests # unit tests (no PDF needed)
```

`process` prints the report and exits with status 1 if any check failed.
`--no-cache` forces a fresh Docling parse; `--output DIR` changes the output root.
`summarize` makes one model call per section (minutes each on a large local model).
`--top-level` keeps it to the chapter-level sections: the top-level nodes that are not
front matter. `--limit N` stops after N summaries.

### Metadata sidecar

Descriptive fields that cannot be read reliably from a PDF (edition, incorporated
standards, document type …) come from a JSON file with `DocumentMetadata` fields,
given with `--metadata` or placed next to the PDF as `<name>.meta.json`. Unknown
keys are rejected, so typos fail loudly. Example: `input/ieee_1076_2000.meta.json`.
`document_type` containing `standard` selects IEEE naming (clause/subclause/annex);
anything else uses section/subsection/chapter/appendix. The same switch sets what
summaries concentrate on: a standard's rules (normative wording kept exactly), or
what the code snippets of any other document show.

### Configuration (`.env` or environment)

| variable | default | meaning |
|---|---|---|
| `KB_OUTPUT_DIR` | `fpga_knowledge/data/output` | knowledge-base root |
| `SUMMARY_ENABLED` | `false` | also summarise after `process` |
| `SUMMARY_MIN_CHARS` / `SUMMARY_MAX_CHARS` | 400 / 24000 | skip tiny sections / summarise an excerpt of huge ones |
| `MIN_TEXT_COVERAGE` | 0.99 | share of PDF words that must land in a section for the check to pass |
| `LARGE_SECTION_CHARS` | 40000 | sections above this are reported (never split arbitrarily) |

LLM access is **not** configured here. Summaries use the repo's single LLM gateway,
`service/llm_service.py` (`LLM_PROVIDER`, `LLM_MODEL`, `OLLAMA_API_BASE`), and the
summarizer refuses to run unless `LLM_PROVIDER=ollama`, because section text is
copyrighted source material that must stay local.

## How extraction works (and why)

```
pdf_parser ──► heading_extractor ──► hierarchy_builder ──► content_extractor ──► validator
 Blocks         Headings               Nodes/tree            sections/*.md         report.json
```

* **Docling** decides *what and where*: segmentation, labels (heading / paragraph /
  list / code / table), reading order, table structure.
* **PyMuPDF** supplies the *exact characters* from the PDF text layer, plus page
  count, bookmarks, fonts and ruling lines. Docling's own text is only used when a
  page has no text layer (scans → OCR). Reason: Docling rewrites characters
  (`NOTE—` → `NOTE-`), inserts spaces at font changes (`formal _generic_clause`) and
  flattens code to one line.
* **Page furniture** (running headers/footers, margin line numbers) is detected by
  repetition and removed *before* Docling sees the page, so it cannot be merged into
  normative text. Counts appear in the report. What else sits on the rows of a
  stripped header or footer goes with it: a logo, a feedback button, the chapter title
  printed beside a stripped `Chapter 3:`. Digits left of the text column count as
  line numbers only when at least 30 % of the pages carry them; on a few pages they
  are table cells and stay.
* **Every word** of the text layer ends in exactly one place — stripped as furniture,
  claimed by one block, or reported as unclaimed — so nothing can disappear silently
  (`text_coverage` check) and nothing is printed twice: an item the layout model draws
  over words another block already holds is skipped. Docling's own text is used only
  in documents with scanned pages.
* **Code / BNF / aligned text** keeps line breaks and indentation. Besides Docling's
  `code` label, any multi-line block whose lines don't reach the justified right
  margin is treated as line-structured (the layout model often labels BNF as prose),
  and so is text set in a fixed-width font.
* **Tables** become Markdown tables only when the PDF draws ruling lines in the
  region *and* the Markdown holds every word exactly once (a cell spanning the
  columns would be repeated in each); otherwise the region is kept as aligned
  preformatted text (column-aligned BNF, attribute definitions, contents and index
  pages are "tables" to the layout model but not to a reader). A picture of a table
  stays a figure.
* **Reading order**: blocks follow the page order, and within a page a block moves up
  past blocks it lies above in the same column (the layout model emits a list's items
  together, ahead of the code between them, also across a page break).
* **Headings**: PDF bookmarks when present; otherwise Docling's heading candidates
  validated by numbering (`3.2.1`, `Annex A`, `A.1`, `Chapter 2`) and typography
  (larger than body, or bold in the heading font family). Unnumbered candidates are
  accepted only when set like a top-level heading. Headings the layout model
  mislabelled are recovered from typography; a bold numbered line the layout model
  merged into a paragraph or code block is cut out into its own block first
  (`headings_split_from_text` in the report); heading-styled lines that still did
  not become headings are listed in the report. Rejected candidates stay in the
  content — nothing is invented and nothing is dropped.
* **Bookmarked PDFs**: a bookmark is matched to a printed heading only as a whole
  title (its words also occur in list items and running text), preferring blocks set
  like a heading; `Ch. 2: Title` / `Appx. A: Title` are read as chapter and appendix,
  with the label line joined to the title wherever it is printed on the page. An
  outline whose single root is the document title is unwrapped, so chapters are the
  top level; the title page and contents ahead of chapter 1 are front matter. A
  leading number is a section number only where it continues the numbering
  (`7 Series Device Clocking` keeps its 7). A bookmark that points ahead of its
  heading is found on the following page; one that cannot be found is reported
  (`bookmarks_located`), never guessed.
* **Sections** hold a node's *own* text (children have their own files); parents'
  page ranges cover their descendants. Large sections without sub-headings in the
  source (e.g. an index) are reported, not split by token count.

### Section file format

```markdown
---
document_id: "IEEE_1076_2000"
node_id: "IEEE_1076_2000/clause_1_1_1"
section_number: "1.1.1"
title: "Entity header"
node_type: "subclause"
parent_id: "IEEE_1076_2000/clause_1_1"
pages: [14, 16]
content_type: "extracted_source"      ← verbatim PDF text; summaries say "generated_summary"
---

# 1.1.1 Entity header

<!-- page 14 -->                       ← PDF page (1-based, as a viewer shows it)
...
```

Node ids are `<document_id>/<local_id>` so a single id identifies its document in a
multi-document knowledge base.

## Validation and report

`report.json` records totals (pages, headings, top-level sections, nested
subsections, tables, code blocks), parser statistics, warnings and these checks:

parser_completed · page_count_matches · headings_found · tables_preserved ·
code_blocks_preserved · text_coverage · bookmarks_located (if the PDF has an outline)
· unique_node_ids · parent_child_consistent · page_ranges_valid ·
section_numbering_preserved (child numbers extend the parent's; siblings run without
gaps or repeats) · content_refs_exist.

`processing_status` in `metadata.json` is `completed`, `completed_with_warnings`
or `failed` (any check failed). A parse that merely finished is not a pass.

## Result on IEEE Std 1076-2000 (`skill references/VHDL/VHDLref 93.pdf`)

299 pages, no bookmarks, margin line numbers on every page. Output: 210 nodes —
clauses 0–14 with all 202 numbered headings (cross-checked against the PDF's own
heading typography), Annexes A–D, front matter and index; 100.00 % of the text
layer's words inside a section; 17 Markdown tables + 38 aligned-text regions;
344 code/BNF listings. Status `completed_with_warnings` (three large sections
without sub-headings: syntax summary, glossary, index).

## Result on IEEE Std 1076-2008 (`skill references/VHDL/vhdl ref 2008.pdf`)

640 pages, no bookmarks, Arial-Bold headings down to five levels. Output: 690
nodes with every numbered heading (three were recovered from paragraphs/code the
layout model had merged them into: 5.3.2.3, 20.2.4.3, G.2.6); 100.00 % of the
text layer's words inside a section; 29 Markdown tables + 76 aligned-text
regions; 694 code/BNF listings. Status `completed_with_warnings`: three large
sections without sub-headings (Annex C, Annex I, index) and one leaf that is
empty in the PDF itself (16.8.2.4.3 is followed directly by 16.8.2.4.4).

## Result on the AMD Vivado guides, 2026.1 (`skill references/AMD/`)

Eight bookmarked PDFs, 2,768 pages, 2,954 nodes. Every bookmark is located, 100 % of
the text layer's words are inside a section, and all checks pass for each document.

| document | guide | pages | nodes | status |
|---|---|---|---|---|
| `AMD_UG901` | Synthesis | 311 | 680 | completed |
| `AMD_UG903` | Using Constraints | 193 | 244 | completed |
| `AMD_UG904` | Implementation | 239 | 343 | completed |
| `AMD_UG906` | Design Analysis and Closure Techniques | 414 | 661 | completed |
| `AMD_UG907` | Power Analysis and Optimization | 131 | 157 | completed |
| `AMD_UG912` | Properties Reference Guide | 354 | 211 | completed_with_warnings (two table-structure notes) |
| `AMD_UG949` | UltraFast Design Methodology | 321 | 498 | completed |
| `AMD_UG974` | UltraScale Architecture Libraries | 805 | 160 | completed_with_warnings (large sections) |

Each PDF has a sidecar next to it (`<name>.meta.json`), so `python -m ingestion process
<pdf>` needs no other argument. `AMD_UG974` is bookmarked only down to the design
element, so each macro or primitive is one node and the largest are far longer than
`LARGE_SECTION_CHARS`; their printed sub-headings (Port Descriptions, VHDL
Instantiation Template …) are not split out.

## Known limitations

* In these guides the code listings have no indentation in the PDF itself, and some
  RTL examples are pictures: for those only the caption and a figure placeholder exist.
* A page set in another orientation (a landscape table page) keeps its footer button
  line: its footer is not at the height of the other pages'.
* Inside narrow table cells the PDF wraps long names without a hyphen; the two parts
  are joined with a space (`almost_em pty`).

* Line-end hyphens are removed when the next line continues in lower case; a
  compound word split at a line end therefore loses its hyphen (`one-dimensional` →
  `onedimensional`). Counted as `line_break_hyphens_joined` in the report.
* Column gaps in code are re-created from glyph positions; tab-aligned comments keep
  their alignment but exact space counts are approximate.
* Figures are not extracted (a placeholder comment marks the position; any text
  inside the figure is kept).
* Two-column pages (e.g. an index) in regions kept as aligned text read row-wise.
* Unnumbered headings set at a size smaller than the top-level heading (e.g.
  "Participants" in the introduction) remain inside their parent's content.

## Adding another document type

Nothing in the pipeline is specific to IEEE 1076. For a Vivado user guide the PDF's
bookmarks drive the hierarchy (`Ch. 2: Vivado Synthesis` → chapter); for a company
coding standard without bookmarks, numbering and typography do. Write a sidecar with
`document_id`, `title`, `document_type`, run `process`, and read the report's checks
and warnings before trusting the output.
