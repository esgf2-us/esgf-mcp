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
    def list_projects() -> list[dict[str, Any]]:
        """List the ESGF projects that can be searched and their facet names.

        Instant (no network). Project names are matched case-insensitively by
        the other tools. `master_id_facets` identify a dataset uniquely.
        """
        return catalog.project_infos()

    @server.tool()
    @expected_errors
    async def list_facet_values(
        facet: str,
        filters: Facets,
        project: str | None = None,
        max_values: int = 50,
    ) -> dict[str, Any]:
        """List the values of one facet among datasets matching `filters`.

        Use it to discover valid values step by step, for example the
        source_ids that have variable_id=tas and experiment_id=historical.
        `filters` must be non-empty because an unfiltered query can be very
        slow; the more specific the filters, the faster the answer. Only the
        project's master-id facets can be listed (see list_projects).
        """
        if not filters:
            raise ValueError("filters must contain at least one facet to keep the query fast")
        project = catalog.normalize_project(project or settings.default_project)
        return await get_runner(settings).run(
            catalog.facet_values, project, filters, facet, max_values
        )

    @server.tool()
    @expected_errors
    async def find_variables(query: str, project: str | None = None) -> dict[str, Any]:
        """Find variables by name or description, e.g. "air temperature" or "tas".

        Returns variable_id with units, CF standard name and long name.
        Supported for CMIP6 and obs4MIPs; not currently for CMIP7.
        """
        project = catalog.normalize_project(project or settings.default_project)
        return await get_runner(settings).run(
            catalog.variables, query, project, settings.max_search_rows
        )
