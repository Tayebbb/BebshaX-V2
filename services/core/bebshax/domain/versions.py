"""Version formatting for HTTP concurrency tokens."""

def format_etag(version: int) -> str:
    """Format an integer Study version as a quoted HTTP ETag."""
    return f'"{version}"'
