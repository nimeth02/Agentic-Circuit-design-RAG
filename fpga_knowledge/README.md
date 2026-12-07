# fpga_knowledge — the knowledge base

The stored, vectorless knowledge base: its data, the shapes of that data and
the one class that reads and writes it. It is built by `ingestion/` and read
by `retrieval/` (see their READMEs); this package imports neither.

```
fpga_knowledge/
├── data/output/<document_id>/
│   ├── tree.json         hierarchy: nodes with id, title, number, type, parent, children, pages
│   ├── metadata.json     document metadata
│   ├── report.json       processing report: counts, checks, warnings
│   ├── sections/*.md     ONE file per node: verbatim extracted text + page markers
│   └── summaries/*.md    optional LLM summaries, stored apart and tagged as generated
├── data/examples/<name>/ second collection: the team's own code examples (demapper, timing recovery, …),
│                         one raw project folder each (spec.json, src/, tb/, constraints/, scripts/),
│                         copied in by hand and read by retrieval/example_library.py; an optional
│                         catalog.json beside the folders sorts the examples into groups
├── data/errors/<id>/     third collection: known errors and how they were fixed (KNOWN_ERRORS), in the same
│                         layout as data/output/: groups, and under each group one section per error, its
│                         title carrying the tool message code and the symptom. Read by the agent's errors lane
├── models/               data shapes of the stored files (DocumentTree, Node, DocumentMetadata, …)
├── storage/              DocumentStore: reads and writes the files above
├── config/               settings (KB_OUTPUT_DIR, KB_EXAMPLES_DIR, KB_ERRORS_DIR and the ingestion thresholds)
└── tests/
```

`data/output/` is build output and is not committed; regenerate it with
`python -m ingestion process <pdf>`.
