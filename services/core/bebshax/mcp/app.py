"""Wiring for the read-only MCP server: real database, real token verification, real search.

select_personas uses the FAKE fixture selector until ML-02 (Pantha) lands; its results carry
pack_id "bn_in_proxy@fake", so a fixture answer is never mistaken for the real pack.

Optional backing services (AX-AI-03): the Customer Genome graph when NEO4J_URI is set, and the research
lakehouse when BEBSHAX_LAKEHOUSE_ROOT is set. Either one missing or misconfigured switches off only its own
tools ("unavailable"); the core tools keep working.
"""
from __future__ import annotations

import logging
import os

from mcp.server.mcpserver import MCPServer
from sqlalchemy.ext.asyncio import async_sessionmaker

from bebshax.api.auth.verifier import FirebaseTokenVerifier
from bebshax.data.database import create_engine
from bebshax.domain.sources.search import PostgresEvidenceSearch
from bebshax.tools.fakes import FakeTools

from .server import Backend, build_server, http_asgi

LOCAL_HOSTS = ["127.0.0.1", "127.0.0.1:*", "localhost", "localhost:*"]
log = logging.getLogger("bebshax.mcp")


def graph_from_env():
    if not os.environ.get("NEO4J_URI", "").strip():
        return None
    try:
        from bebshax.graph.store import GraphStore
        return GraphStore.from_env()
    except Exception:   # missing driver or credentials: Genome tools report "unavailable"
        log.warning("Customer Genome graph disabled: NEO4J_* settings are incomplete", exc_info=True)
        return None


def lakehouse_from_env():
    root = os.environ.get("BEBSHAX_LAKEHOUSE_ROOT", "").strip()
    if not root:
        return None
    try:
        from bebshax.lakehouse.store import Lakehouse
        return Lakehouse(root)
    except ImportError:   # deltalake/duckdb not installed: analytics tools report "unavailable"
        log.warning("Research lakehouse disabled: its libraries are not installed", exc_info=True)
        return None


def default_backend(*, stdio_token: str | None = None) -> Backend:
    sessions = async_sessionmaker(create_engine())
    tools = FakeTools(data=None).registry()
    tools.impls["search_evidence"] = PostgresEvidenceSearch(sessions)
    return Backend(sessions=sessions, verifier=FirebaseTokenVerifier(os.environ.get("FIREBASE_PROJECT_ID")),
                   tools=tools, stdio_token=stdio_token, graph=graph_from_env(), lakehouse=lakehouse_from_env())


def stdio_server() -> MCPServer:
    """For a local MCP client (for example MCP Inspector). The caller's Firebase ID token is read
    from BEBSHAX_MCP_TOKEN and verified exactly like an API bearer token."""
    return build_server(default_backend(stdio_token=os.environ.get("BEBSHAX_MCP_TOKEN") or None))


def http_app():
    """Streamable HTTP at /mcp. Each request must carry `Authorization: Bearer <Firebase ID token>`.
    Stateless JSON responses: no MCP session state is kept between requests. Accepted Host headers:
    BEBSHAX_MCP_ALLOWED_HOSTS (comma-separated) plus localhost."""
    extra = [h.strip() for h in os.environ.get("BEBSHAX_MCP_ALLOWED_HOSTS", "").split(",") if h.strip()]
    return http_asgi(build_server(default_backend()), LOCAL_HOSTS + extra)
