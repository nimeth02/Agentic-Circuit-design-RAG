# ingestion/scripts/process_document.py — command line entry point
#
#   python -m ingestion process  <pdf> [--document-id ID] [--metadata meta.json] [--summarize] [--no-cache]
#   python -m ingestion summarize <document_id> [--limit N] [--top-level]
#   python -m ingestion show      <document_id>
#
# Exit status is 1 when the processing report has a failed check.

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from fpga_knowledge.config import get_settings
from fpga_knowledge.models import ProcessingReport
from fpga_knowledge.storage import DocumentStore


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ingestion", description="Local PDF -> hierarchical knowledge base")
    parser.add_argument("--output", type=Path, help="knowledge base directory (default: KB_OUTPUT_DIR)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("process", help="parse a PDF into tree.json, sections/*.md, metadata.json, report.json")
    p.add_argument("pdf", type=Path)
    p.add_argument("--document-id")
    p.add_argument("--metadata", type=Path, help="JSON sidecar with DocumentMetadata fields (default: <pdf>.meta.json)")
    p.add_argument("--summarize", action="store_true", help="also generate summaries (or set SUMMARY_ENABLED=true)")
    p.add_argument("--no-cache", action="store_true", help="re-run the Docling parse even if a cached result exists")

    s = sub.add_parser("summarize", help="generate summaries for a processed document (local LLM only)")
    s.add_argument("document_id")
    s.add_argument("--limit", type=int, help="summarise at most N sections (smoke test)")
    s.add_argument("--top-level", action="store_true",
                   help="summarise only the chapter-level sections (top level, front matter left out)")

    sub.add_parser("show", help="print the hierarchy of a processed document").add_argument("document_id")

    args = parser.parse_args(argv)
    settings = get_settings()
    storage = DocumentStore(args.output or settings.kb_output_dir)

    if args.command == "process":
        from ingestion.pipeline import process_document

        report = process_document(args.pdf, document_id=args.document_id, metadata_path=args.metadata,
                                  storage=storage, settings=settings, use_cache=not args.no_cache)
        print_report(report, storage.document_dir(report.document_id))
        if args.summarize or settings.summary_enabled:
            _summarize(storage, report.document_id, None)
        return 0 if report.passed else 1

    if args.command == "summarize":
        _summarize(storage, args.document_id, args.limit, args.top_level)
        return 0

    tree = storage.load_tree(args.document_id)
    print(f"{tree.document_id}: {tree.title} ({tree.page_count} pages)")
    for node in tree.walk():
        number = f"{node.section_number} " if node.section_number else ""
        print(f"{'  ' * (node.level - 1)}{number}{node.title}  [p{node.page_start}-{node.page_end}] {node.node_id}")
    return 0


def _summarize(storage: DocumentStore, document_id: str, limit: int | None, top_level_only: bool = False) -> None:
    from ingestion.processors.summary_generator import summarize_document

    counts = summarize_document(storage, document_id, limit=limit, top_level_only=top_level_only)
    print("summaries:", ", ".join(f"{k} {v}" for k, v in counts.items()))


def print_report(report: ProcessingReport, where: Path) -> None:
    print(f"\n{report.document_id}: {report.status.upper()}  ->  {where}")
    print(f"  pages {report.total_pages} | headings {report.total_headings} "
          f"(top-level {report.total_sections}, nested {report.total_subsections}) | "
          f"tables {report.total_tables} | code blocks {report.total_code_blocks}")
    for check in report.checks:
        print(f"  [{'ok' if check.passed else 'FAIL'}] {check.name}: {check.detail}")
    if report.warnings:
        print(f"  warnings ({len(report.warnings)}):")
        for warning in report.warnings[:15]:
            print(f"    - {warning}")
        if len(report.warnings) > 15:
            print(f"    ... see report.json for {len(report.warnings) - 15} more")


if __name__ == "__main__":
    sys.exit(main())
