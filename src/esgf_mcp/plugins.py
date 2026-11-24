from collections.abc import Callable
from importlib.metadata import entry_points

from mcp.server.fastmcp import FastMCP

from esgf_mcp.config import Settings

GROUP = "esgf_mcp.plugins"

Plugin = Callable[[FastMCP, Settings], None]


def load_plugins(server: FastMCP, settings: Settings) -> list[str]:
    """Register every enabled plugin on ``server`` and return their names."""
    loaded = []
    for ep in sorted(entry_points(group=GROUP), key=lambda e: e.name):
        if settings.plugins and ep.name not in settings.plugins:
            continue
        ep.load()(server, settings)
        loaded.append(ep.name)
    return loaded
