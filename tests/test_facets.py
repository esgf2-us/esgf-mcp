import asyncio
import time

import pytest

from esgf_mcp.config import Settings
from esgf_mcp.core import catalog
from esgf_mcp.core.runner import Runner
from esgf_mcp.server import create_server


def test_normalize_project_is_case_insensitive():
    assert catalog.normalize_project("cmip7") == "CMIP7"
    assert catalog.normalize_project(" input4mips ") == "input4MIPs"
    assert catalog.normalize_project("OBS4MIPS") == "obs4MIPs"
    assert catalog.normalize_project("cmip6") == "CMIP6"


def test_normalize_project_rejects_unknown():
    with pytest.raises(ValueError, match="supported:.*CMIP7"):
        catalog.normalize_project("cmip99")


async def test_runner_times_out_with_guidance():
    runner = Runner(timeout=0.2, concurrency=1)
    with pytest.raises(TimeoutError, match="add more facet filters"):
        await runner.run(time.sleep, 1.0)


async def test_runner_holds_slot_until_timed_out_call_finishes():
    runner = Runner(timeout=0.1, concurrency=1)
    with pytest.raises(TimeoutError):
        await runner.run(time.sleep, 0.6)
    started = time.monotonic()
    assert await runner.run(lambda: "ok") == "ok"
    # the second call had to wait for the first (still running) thread to finish
    assert time.monotonic() - started > 0.3


async def test_runner_limits_concurrency():
    runner = Runner(timeout=5, concurrency=2)
    active, peak = 0, 0

    def work():
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        time.sleep(0.1)
        active -= 1

    await asyncio.gather(*(runner.run(work) for _ in range(6)))
    assert peak == 2


async def test_list_projects_offline():
    server = create_server(Settings())
    res = await server.call_tool("list_projects", {})
    projects = {p["name"]: p for p in res.structured_content["result"]}
    assert {"CMIP6", "CMIP7", "input4MIPs", "obs4MIPs"} <= set(projects)
    assert "source_id" in projects["CMIP7"]["master_id_facets"]
    assert projects["CMIP6"]["variable_facet"] == "variable_id"


async def test_list_facet_values_requires_filters_and_normalizes(monkeypatch):
    seen = {}

    def fake(project, filters, facet, max_values):
        seen.update(project=project, filters=filters, facet=facet)
        return {"values": []}

    monkeypatch.setattr(catalog, "facet_values", fake)
    server = create_server(Settings())
    with pytest.raises(Exception, match="at least one facet"):
        await server.call_tool("list_facet_values", {"facet": "source_id", "filters": {}})
    await server.call_tool(
        "list_facet_values",
        {"facet": "source_id", "filters": {"variable_id": "tas"}, "project": "cmip7"},
    )
    assert seen["project"] == "CMIP7"


@pytest.mark.network
def test_live_facet_values_and_variables():
    out = catalog.facet_values(
        "CMIP7",
        {"variable_id": "tas", "experiment_id": "historical", "source_id": "ACCESS-ESM1-6"},
        "frequency",
        10,
    )
    assert out["datasets_matched"] > 0
    assert sum(v["datasets"] for v in out["values"]) == out["datasets_matched"]
    with pytest.raises(ValueError, match="cannot be listed"):
        catalog.facet_values("CMIP7", {"variable_id": "tas", "source_id": "ACCESS-ESM1-6"}, "nope", 5)
    v = catalog.variables("air temperature", "CMIP6", 50)
    assert "ta" in {row["variable_id"] for row in v["variables"]}
    with pytest.raises(ValueError, match="not supported for CMIP7"):
        catalog.variables("air temperature", "CMIP7", 50)
