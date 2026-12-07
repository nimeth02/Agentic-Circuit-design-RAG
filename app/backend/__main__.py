import os

import uvicorn

# 8001 by default: the Hardware Agent project's server uses 8000.
PORT = int(os.getenv("APP_PORT") or 8001)

if __name__ == "__main__":
    uvicorn.run("app.backend.main:app", host="127.0.0.1", port=PORT, reload=True)
