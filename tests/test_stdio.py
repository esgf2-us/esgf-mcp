"""Tests that talk to the server the way a real client does (separate process)."""

import subprocess
import sys
import textwrap

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = StdioServerParameters(command=sys.executable, args=["-m", "esgf_mcp.server", "serve"])


async def test_stdio_roundtrip_offline():
    async with stdio_client(SERVER) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = {t.name for t in (await session.list_tools()).tools}
            assert {"search_datasets", "plan_download", "generate_script",
                    "list_projects", "list_facet_values", "find_variables"} <= tools

            res = await session.call_tool("list_projects", {})
            assert not res.is_error, res.content
            names = {p["name"] for p in res.structured_content["result"]}
            assert {"CMIP6", "CMIP7", "input4MIPs", "obs4MIPs"} <= names

            # expected failures must reach the agent with their guidance intact
            res = await session.call_tool(
                "search_datasets", {"facets": {"variable_id": "tas"}, "project": "cmip99"}
            )
            assert res.is_error
            assert "supported:" in res.content[0].text and "CMIP7" in res.content[0].text

            res = await session.call_tool("list_facet_values", {"facet": "source_id", "filters": {}})
            assert res.is_error and "at least one facet" in res.content[0].text


def test_preload_leaves_sigint_handler_alone():
    code = textwrap.dedent(
        """
        import signal
        before = signal.getsignal(signal.SIGINT)
        from esgf_mcp.core import catalog
        catalog.preload()
        assert signal.getsignal(signal.SIGINT) is before, "SIGINT handler was replaced"
        import threading
        out = []
        t = threading.Thread(target=lambda: out.append(catalog.project_infos()))
        t.start(); t.join()
        assert out and out[0], "tools could not use intake-esgf from a worker thread"
        """
    )
    run = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
