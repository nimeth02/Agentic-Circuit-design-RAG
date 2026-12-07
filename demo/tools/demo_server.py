# Starts a second copy of the Agentic Hardware RAG app for recording a demo.
# It differs from the normal instance in two ways only:
#   - it listens on another port (8011), so the instance in daily use is untouched
#   - its run history goes to a separate, empty database, so the demo neither shows
#     nor adds to the real history
# The project's own code is imported as is; nothing in the project folder is changed.
#
# Run with the project's Python, from the project root:
#     .venv/Scripts/python.exe <this file> <path to demo history db> [port]
import pathlib
import sys

import uvicorn

sys.path.insert(0, str(pathlib.Path.cwd()))

from app.backend import run_history  # noqa: E402

run_history.DB_PATH = pathlib.Path(sys.argv[1])

from app.backend.main import app  # noqa: E402

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[2]) if len(sys.argv) > 2 else 8011, log_level="warning")
