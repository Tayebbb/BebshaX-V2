"""Graph nodes. Each is `async (state, runtime) -> update`; framework-specific bits stay thin so the
asyncio fallback (ADR-001) could rewire them."""
