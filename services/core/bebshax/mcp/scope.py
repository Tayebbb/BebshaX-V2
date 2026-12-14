"""Shared plumbing for every MCP tool: the backend, token checks and workspace scoping (AI-13, AX-AI-03).

A tool never trusts a workspace from its arguments. It names a Run (or a Study), and the workspace comes
from the API's own authorization query. A missing id and an id in someone else's Workspace give the same
"Not found." (EV-07). Optional backing services (the Customer Genome graph, the research lakehouse) are
fields on Backend; when one is switched off or failing, its tools say "unavailable" and the rest keep working.
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol, TypeVar

from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError as SdkToolError
from mcp_types import ToolAnnotations
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bebshax.api.auth.verifier import VerifiedIdentity
from bebshax.api.errors import ApiError
from bebshax.api.workspaces.access import resolve_resource_workspace
from bebshax.data.models.runs import Run
from bebshax.data.models.studies import Study
from bebshax.tools.registry import Scope, ToolRegistry

if TYPE_CHECKING:
    from bebshax.graph.store import GraphStore
    from bebshax.lakehouse.store import Lakehouse

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
NOT_FOUND = "Not found."
log = logging.getLogger("bebshax.mcp")
T = TypeVar("T")


class Verifier(Protocol):
    async def verify(self, token: str) -> VerifiedIdentity: ...


class McpToolError(SdkToolError):
    """Shown to the MCP client as the tool's error text. Never carries internal details."""


@dataclass
class Backend:
    sessions: async_sessionmaker[AsyncSession]
    verifier: Verifier
    tools: ToolRegistry
    stdio_token: str | None = None      # only for the local stdio transport
    graph: GraphStore | None = None     # Customer Genome (Neo4j); None when NEO4J_URI is unset
    lakehouse: Lakehouse | None = None  # research snapshots (Delta + DuckDB); None when not configured


def _bearer(ctx: Context | None, fallback: str | None) -> str:
    headers = None
    if ctx is not None:
        try:
            headers = ctx.headers
        except ValueError:
            headers = None
    if headers is not None:  # HTTP: the header is the only accepted credential
        value = headers.get("authorization") or headers.get("Authorization") or ""
        scheme, _, token = value.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise McpToolError("A valid bearer token is required.")
        return token.strip()
    if fallback:
        return fallback
    raise McpToolError("A valid bearer token is required.")


async def _identity(b: Backend, ctx: Context | None) -> VerifiedIdentity:
    try:
        return await b.verifier.verify(_bearer(ctx, b.stdio_token))
    except ApiError:
        raise McpToolError("A valid bearer token is required.") from None


async def _authorize(b: Backend, identity: VerifiedIdentity, model: type, resource_id: str, filters=()) -> str:
    try:
        async with b.sessions() as session:
            access = await resolve_resource_workspace(session, identity, model, resource_id, filters=filters)
    except ApiError:
        raise McpToolError(NOT_FOUND) from None  # missing and foreign look the same
    return access.workspace_id


async def _scope(b: Backend, ctx: Context | None, run_id: str) -> Scope:
    identity = await _identity(b, ctx)
    return Scope(await _authorize(b, identity, Run, run_id), run_id)


async def study_scope(b: Backend, ctx: Context | None, study_id: str, run_ids: tuple[str, ...] = ()) -> str:
    """Authorize a Study, and each named Run as a Run of that Study. Returns the workspace id."""
    identity = await _identity(b, ctx)
    workspace_id = await _authorize(b, identity, Study, study_id)
    for run_id in run_ids:
        if await _authorize(b, identity, Run, run_id, filters=(Run.study_id == study_id,)) != workspace_id:
            raise McpToolError(NOT_FOUND)
    return workspace_id


def require(service: T | None, tool: str, what: str) -> T:
    if service is None:
        raise McpToolError(f"{tool} is unavailable: the {what} is not configured on this server.")
    return service


async def off_thread(tool: str, fn: Callable[..., T], *args: Any) -> T:
    """Run a blocking read (Neo4j driver, DuckDB) off the event loop. Its failures become clear tool errors."""
    try:
        return await asyncio.to_thread(fn, *args)
    except McpToolError:   # a deliberate answer such as "Not found."
        raise
    except Exception:
        log.warning("%s backing service failed", tool, exc_info=True)
        raise McpToolError(f"{tool} is unavailable right now.") from None
