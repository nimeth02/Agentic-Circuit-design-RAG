# app/backend/dummy_data.py — PLACEHOLDER data behind the API
#
# There is no storage, no real ingestion pipeline and no agent yet. This module
# fakes all three so the API and UI can be built first:
#   - documents live in a dict in this process and vanish on restart
#   - uploaded content is measured and thrown away, never parsed or kept
#   - retrieval ranks a fixed set of canned chunks by keyword overlap
#
# The routes only call the functions below, so replacing this module with the
# real ingestion/ and retrieval code should not change the API.

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone

from app.backend.schemas import Chunk, Document

_DUMMY_CHUNK_BYTES = 800  # pretend one chunk per ~800 bytes


def _seed(doc_id: str, name: str, size_bytes: int, chunk_count: int) -> Document:
    return Document(
        id=doc_id,
        name=name,
        source_type="file",
        size_bytes=size_bytes,
        chunk_count=chunk_count,
        status="ingested",
        created_at=datetime(2026, 11, 1, 9, 0, tzinfo=timezone.utc),
    )


_documents: dict[str, Document] = {
    d.id: d
    for d in (
        _seed("doc-basys3", "basys3_reference_manual.pdf", 2_413_568, 3),
        _seed("doc-axi", "axi4_lite_protocol_notes.md", 18_240, 3),
        _seed("doc-uart", "uart_tx.v", 3_112, 2),
        _seed("doc-timing", "timing_closure_guide.pdf", 1_048_576, 3),
    )
}

# (chunk_id, document_id, text)
_CHUNKS: list[tuple[str, str, str]] = [
    ("basys3-01", "doc-basys3",
     "The Basys 3 board is built around a Xilinx Artix-7 FPGA (XC7A35T-1CPG236C) with "
     "33,280 logic cells, 1,800 Kbits of block RAM and five clock management tiles."),
    ("basys3-02", "doc-basys3",
     "A single 100 MHz oscillator is connected to pin W5, an MRCC clock-capable input. "
     "Use a clocking wizard MMCM or PLL to derive other clock frequencies from it."),
    ("basys3-03", "doc-basys3",
     "User I/O includes 16 slide switches, 16 LEDs, 5 push buttons and a 4-digit "
     "7-segment display. The display anodes and cathodes are active low."),
    ("axi-01", "doc-axi",
     "AXI4-Lite has five independent channels: write address, write data, write "
     "response, read address and read data. Each uses a VALID/READY handshake."),
    ("axi-02", "doc-axi",
     "A transfer happens on the rising clock edge where both VALID and READY are high. "
     "A source must not wait for READY before asserting VALID."),
    ("axi-03", "doc-axi",
     "AXI4-Lite does not support burst transfers: every transaction carries a single "
     "data beat, and the data bus is 32 or 64 bits wide."),
    ("uart-01", "doc-uart",
     "The UART transmitter shifts out one start bit, eight data bits LSB first and one "
     "stop bit. A baud tick generator divides the system clock down to the baud rate."),
    ("uart-02", "doc-uart",
     "The transmitter state machine has four states: IDLE, START, DATA and STOP. "
     "tx_busy stays high from the start bit until the stop bit completes."),
    ("timing-01", "doc-timing",
     "A setup violation occurs when data arrives too late before the capturing clock "
     "edge. Negative worst setup slack (WNS) means the design fails at that frequency."),
    ("timing-02", "doc-timing",
     "Hold violations occur when data changes too soon after the clock edge. They do "
     "not depend on clock frequency and are fixed by adding delay to the data path."),
    ("timing-03", "doc-timing",
     "To close timing, reduce logic levels on the critical path by pipelining, and "
     "use a two flip-flop synchronizer on every signal crossing clock domains."),
]

_STOPWORDS = frozenset(
    "a an and are as at be by do does for from how in is it of on or that the to "
    "what when where which why with".split()
)


def _tokens(text: str) -> set[str]:
    words = (t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in _STOPWORDS)
    # Crude plural folding so "violation" matches "violations".
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words}


# ── documents ───────────────────────────────────────────────────────────────

def add_document(name: str, source_type: str, size_bytes: int) -> Document:
    """Register a document as 'ingested'. The content itself is not kept."""
    doc = Document(
        id=f"doc-{uuid.uuid4().hex[:8]}",
        name=name,
        source_type=source_type,
        size_bytes=size_bytes,
        chunk_count=max(1, -(-size_bytes // _DUMMY_CHUNK_BYTES)),
        status="ingested",
        created_at=datetime.now(timezone.utc),
    )
    _documents[doc.id] = doc
    return doc


def list_documents() -> list[Document]:
    return sorted(_documents.values(), key=lambda d: d.created_at, reverse=True)


def get_document(doc_id: str) -> Document | None:
    return _documents.get(doc_id)


def delete_document(doc_id: str) -> bool:
    return _documents.pop(doc_id, None) is not None


# ── retrieval ───────────────────────────────────────────────────────────────

def search(query: str, top_k: int) -> list[Chunk]:
    """Rank the canned chunks by the share of query words they contain."""
    query_tokens = _tokens(query)
    if not query_tokens:
        return []

    results: list[Chunk] = []
    for chunk_id, doc_id, text in _CHUNKS:
        doc = _documents.get(doc_id)
        if doc is None:  # its document was deleted
            continue
        overlap = len(query_tokens & _tokens(text))
        if overlap:
            results.append(Chunk(
                chunk_id=chunk_id,
                document_id=doc_id,
                document_name=doc.name,
                text=text,
                score=round(overlap / len(query_tokens), 3),
            ))
    results.sort(key=lambda c: c.score, reverse=True)
    return results[:top_k]
