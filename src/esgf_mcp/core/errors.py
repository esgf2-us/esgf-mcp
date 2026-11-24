import functools
import inspect
from collections.abc import Callable
from typing import Any

from mcp.server.mcpserver.exceptions import ToolError

# Failures our code raises deliberately, with a message meant for the agent.
# MCPServer v2 hides every other exception behind "Error executing tool <name>".
EXPECTED = (ValueError, TimeoutError)


def expected_errors(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Re-raise expected failures as ToolError so the model sees the message."""
    if inspect.iscoroutinefunction(fn):

        @functools.wraps(fn)
        async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
            try:
                return await fn(*args, **kwargs)
            except EXPECTED as exc:
                raise ToolError(str(exc)) from exc

        return async_wrapper

    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return fn(*args, **kwargs)
        except EXPECTED as exc:
            raise ToolError(str(exc)) from exc

    return wrapper
