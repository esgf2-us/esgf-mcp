from typing import Any

from mcp.server.mcpserver import MCPServer

from esgf_mcp.config import Settings
from esgf_mcp.core import catalog, plan, scripts
from esgf_mcp.core.errors import expected_errors
from esgf_mcp.core.runner import get_runner
from esgf_mcp.core.schemas import Facets, ScriptKind


def register(server: MCPServer, settings: Settings) -> None:
    async def _plan(facets: Facets, project: str | None):
        project = catalog.normalize_project(project or settings.default_project)
        infos = await get_runner(settings).run(
            catalog.file_infos, project, facets, tuple(settings.globus_allow_collections)
        )
        return project, plan.build_plan(project, facets, infos)

    @server.tool()
    @expected_errors
    async def plan_download(
        facets: Facets, project: str | None = None
    ) -> dict[str, Any]:
        """Plan a data download without moving any data.

        Resolves the files matching `facets` (same form as search_datasets) and
        returns totals, warnings and a capped sample of per-file sources (HTTPS,
        Globus, OPeNDAP, checksums). Use generate_script to get a script that
        performs the download on the user's machine.
        """
        project, p = await _plan(facets, project)
        sample = p.files[: settings.max_search_rows]
        return {
            "project": project,
            "total_files": p.total_files,
            "total_bytes": p.total_bytes,
            "warnings": p.warnings,
            "files_shown": len(sample),
            "files": [f.model_dump() for f in sample],
        }

    @server.tool()
    @expected_errors
    async def generate_script(
        kind: ScriptKind,
        facets: Facets,
        project: str | None = None,
        destination: str | None = None,
        globus_endpoint: str | None = None,
    ) -> dict[str, Any]:
        """Generate a script that downloads the matching files; nothing is run here.

        kind: "https" (self-contained Python, checksum-verified), "globus_cli"
        (bash using the Globus CLI; needs `globus_endpoint`, the destination
        collection UUID, and `destination` as a path on it), or "intake_esgf"
        (Python using intake-esgf locally; optional `globus_endpoint`), or "stream"
        (Python listing every file's OPeNDAP link; no download, no intake-esgf).
        For "https", `destination` is the default local directory.
        Returns {kind, filename, script, notes}; the user or agent runs it locally.
        """
        project, p = await _plan(facets, project)
        return scripts.generate(kind, p, project, facets, destination, globus_endpoint)
