# esgf-mcp

Extensible MCP server for ESGF data discovery and access, built on `intake-esgf`.
Capabilities are plugins registered under the `esgf_mcp.plugins` entry-point group.

```
uv sync --extra dev
uv run esgf-mcp serve                          # stdio
uv run esgf-mcp serve --transport streamable-http
uv run pytest
```
