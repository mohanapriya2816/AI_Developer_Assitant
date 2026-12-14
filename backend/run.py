"""Start the backend:  python run.py

Why not `uvicorn --reload`? On Windows, reload mode switches Python to an event loop that
cannot start the MCP server subprocess. Running through this file avoids that.
"""
import asyncio
import sys

import uvicorn

from app.config import get_settings

if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    settings = get_settings()
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=False)
