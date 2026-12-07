# retrieval/example_library.py — read the collection of code examples
#
# One folder per example, kept as the project was left:
#   <examples dir>/<example id>/spec.json                           optional; "entity_name" and "description" say what it is
#                               src/ constraints/ scripts/ tb/ ...  its source files
#   <examples dir>/catalog.json                                     optional; the examples sorted into groups
# Vectorless, like the tree retriever: an example is chosen by its description and
# returned as the original text of its files. Tool output and old versions
# (simulator and implementation runs, history) are never read.
#
# catalog.json holds the card of every example and the group it was sorted into, so that
# a large collection is read from one file and chosen from group by group. An example
# the catalog does not list is read from its folder and is in the group UNSORTED. No
# script writes the catalog yet: without the file, every example is in that one group.

from __future__ import annotations

import json
from pathlib import Path

from fpga_knowledge.config import get_settings

SOURCE_TYPES = {".vhd", ".vhdl", ".v", ".sv", ".xdc", ".tcl", ".m"}
HDL_TYPES = {".vhd", ".vhdl", ".v", ".sv"}
SKIPPED_DIRS = {"work_proj", "impl_out", "history"}     # tool output and old versions; so is every ".name" folder
READ_FIRST = ("src", "constraints", "scripts", "tb")    # folders read in this order, anything else after them
MAX_EXAMPLE_CHARS = 40000                               # per example; a longer one is cut there
SPEC = "spec.json"
CATALOG = "catalog.json"
UNSORTED = "unsorted"

# The parts of an example that can be read apart from the rest, each as a test on a file's top
# folder and type: a request for RTL needs the design, a request for a testbench the testbench,
# a request for test vectors the MATLAB script that makes them. None of them needs the
# constraints and build scripts around them.
PARTS = {
    "design": lambda top, suffix: suffix in HDL_TYPES and top != "tb",       # VHDL / Verilog outside tb/
    "testbench": lambda top, suffix: suffix in HDL_TYPES and top == "tb",    # VHDL / Verilog inside tb/
    "test_vectors": lambda top, suffix: suffix == ".m",                      # MATLAB, e.g. gen_test_vectors.m
}


class ExampleLibrary:
    def __init__(self, root: Path | None = None) -> None:
        self.root = Path(root or get_settings().kb_examples_dir)
        self._catalog: dict | None = None      # read once: a library is made for one run

    def example_ids(self) -> list[str]:
        """The folders that hold at least one source file. A folder the catalog lists is not searched again."""
        if not self.root.is_dir():
            return []
        listed = self.catalog()["examples"]
        return sorted(p.name for p in self.root.iterdir() if p.is_dir() and (p.name in listed or self._sources(p)))

    def card(self, example_id: str) -> dict:
        """What an example is, for choosing one: its id, the entity name and description
        from spec.json (empty without one), the names of its source files and its group.
        Taken from the catalog when it lists the example, else read from the folder."""
        listed = self.catalog()["examples"].get(example_id)
        if not isinstance(listed, dict):
            return self.folder_card(example_id)
        return {"id": example_id, "entity": "", "description": "", "files": [], "group": UNSORTED} | listed

    def folder_card(self, example_id: str) -> dict:
        """The card as the example's folder gives it, whatever the catalog says."""
        folder = self.root / example_id
        spec = self._spec(folder)
        return {"id": example_id, "entity": str(spec.get("entity_name") or ""), "description": str(spec.get("description") or ""),
                "files": [_name(folder, path) for path in self._sources(folder)], "group": UNSORTED}

    def groups(self) -> dict[str, str]:
        """The groups the catalog sorts the examples into: name -> what the group holds."""
        return self.catalog()["groups"]

    def catalog(self) -> dict:
        """catalog.json as {"groups": {name: what it holds}, "examples": {id: card without the id}};
        both empty when there is no catalog, or it cannot be read."""
        if self._catalog is None:
            try:
                data = json.loads((self.root / CATALOG).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = {}
            data = data if isinstance(data, dict) else {}
            self._catalog = {key: data[key] if isinstance(data.get(key), dict) else {} for key in ("groups", "examples")}
        return self._catalog

    def read(self, example_id: str, part: str | None = None) -> list[dict]:
        """The example as text, each file as {"example", "file", "text"}: spec.json first
        (what the code was written to do), then the source files. `part` names one of
        PARTS: only the source files of that part are read, after spec.json."""
        folder = self.root / example_id
        sources = self._sources(folder)
        if part:
            sources = [path for path in sources if PARTS[part](_top(folder, path), path.suffix.lower())]
        paths = ([folder / SPEC] if (folder / SPEC).is_file() else []) + sources
        files, left = [], MAX_EXAMPLE_CHARS
        for path in paths:
            text = path.read_text(encoding="utf-8", errors="replace")[:left]
            if text.strip():
                files.append({"example": example_id, "file": _name(folder, path), "text": text})
                left -= len(text)
            if left <= 0:
                break
        return files

    # ── internals ──
    def _sources(self, folder: Path) -> list[Path]:
        """Source files of one example, the design first; tool output is skipped."""
        def order(path: Path) -> tuple[int, str]:
            top = _top(folder, path)
            return (READ_FIRST.index(top) if top in READ_FIRST else len(READ_FIRST), _name(folder, path))

        found = [path for path in folder.rglob("*")
                 if path.is_file() and path.suffix.lower() in SOURCE_TYPES
                 and not any(part in SKIPPED_DIRS or part.startswith(".") for part in path.relative_to(folder).parts[:-1])]
        return sorted(found, key=order)

    def _spec(self, folder: Path) -> dict:
        try:
            spec = json.loads((folder / SPEC).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            return {}
        return spec if isinstance(spec, dict) else {}


def _name(folder: Path, path: Path) -> str:
    return "/".join(path.relative_to(folder).parts)


def _top(folder: Path, path: Path) -> str:
    """The folder of the example a file is in: "src", "tb", ...; "" for a file beside spec.json."""
    parts = path.relative_to(folder).parts
    return parts[0] if len(parts) > 1 else ""
