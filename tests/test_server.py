from esgf_mcp.config import Settings
from esgf_mcp.core import catalog
from esgf_mcp.server import create_server


async def test_search_tool_registered_and_called(monkeypatch):
    seen = {}

    def fake_search(project, facets, max_rows):
        seen.update(project=project, facets=facets, max_rows=max_rows)
        return {"project": project, "total": 0, "rows": []}

    monkeypatch.setattr(catalog, "search", fake_search)
    server = create_server(Settings(max_search_rows=5))

    names = [t.name for t in await server.list_tools()]
    assert "search_datasets" in names

    await server.call_tool("search_datasets", {"facets": {"variable_id": "tas"}})
    assert seen == {
        "project": "CMIP6",
        "facets": {"variable_id": "tas"},
        "max_rows": 5,
    }
