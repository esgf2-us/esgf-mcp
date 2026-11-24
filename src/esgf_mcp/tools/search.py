from typing import Any

from mcp.server.mcpserver import MCPServer

from esgf_mcp.config import Settings
from esgf_mcp.core import catalog
from esgf_mcp.core.errors import expected_errors
from esgf_mcp.core.runner import get_runner
from esgf_mcp.core.schemas import Facets


def register(server: MCPServer, settings: Settings) -> None:
    @server.tool()
    @expected_errors
    async def search_datasets(
        facets: Facets, project: str | None = None
    ) -> dict[str, Any]:
        """Search ESGF for datasets.

        `facets` maps facet names to a value or list of values, e.g.
        {"variable_id": "tas", "experiment_id": "historical", "frequency": "mon"}.
        Use list_projects and list_facet_values to find valid names and values.
        Broad queries can be slow; narrow them with more facets.
        Returns matching dataset records (capped) and the total match count.
        """
        project = catalog.normalize_project(project or settings.default_project)
        return await get_runner(settings).run(
            catalog.search, project, facets, settings.max_search_rows
        )
