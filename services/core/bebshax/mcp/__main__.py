"""Run the read-only BebshaX MCP server.

    python -m bebshax.mcp                 # stdio; needs BEBSHAX_MCP_TOKEN and DATABASE_URL
    python -m bebshax.mcp --http --port 8765   # streamable HTTP at http://127.0.0.1:8765/mcp
"""
from __future__ import annotations

import argparse


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m bebshax.mcp")
    ap.add_argument("--http", action="store_true", help="serve streamable HTTP at /mcp instead of stdio")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    if args.http:
        import uvicorn

        from .app import http_app

        uvicorn.run(http_app(), host=args.host, port=args.port)
    else:
        from .app import stdio_server

        stdio_server().run("stdio")


if __name__ == "__main__":
    main()
