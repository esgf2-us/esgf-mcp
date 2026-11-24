import asyncio
from typing import Any

from mcp.server.mcpserver import MCPServer

from esgf_mcp.config import Settings
from esgf_mcp.core import catalog


def register(server: MCPServer, settings: Settings) -> None:
    @server.tool()
    async def search_datasets(
        facets: dict[str, Any], project: str | None = None
    ) -> dict[str, Any]:
        """Search ESGF for datasets.

        `facets` maps facet names to a value or list of values, e.g.
        {"variable_id": "tas", "experiment_id": "historical", "frequency": "mon"}.
        Returns matching dataset records (capped) and the total match count.
        """
        return await asyncio.to_thread(
            catalog.search,
            project or settings.default_project,
            facets,
            settings.max_search_rows,
        )
