from pathlib import Path

import uvicorn

if __name__ == "__main__":
    # Reloads when HQ's own code changes; domain files are read fresh on every page anyway.
    uvicorn.run("hq.web:app", host="127.0.0.1", port=8765, reload=True,
                reload_dirs=[str(Path(__file__).parent)])
