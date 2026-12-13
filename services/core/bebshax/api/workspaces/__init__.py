"""Shared Workspace bootstrap and authorization primitives."""

from .access import WorkspaceAccess, resolve_resource_workspace, resolve_workspace_access
from .bootstrap import (
    DEFAULT_DEMO_WORKSPACE_NAME,
    DemoWorkspace,
    bootstrap_demo_workspace,
    ensure_demo_workspace,
)
from .dependencies import (
    require_resource_access,
    require_workspace_read,
    require_workspace_write,
)

__all__ = [
    "DEFAULT_DEMO_WORKSPACE_NAME",
    "DemoWorkspace",
    "WorkspaceAccess",
    "bootstrap_demo_workspace",
    "ensure_demo_workspace",
    "require_resource_access",
    "require_workspace_read",
    "require_workspace_write",
    "resolve_resource_workspace",
    "resolve_workspace_access",
]
