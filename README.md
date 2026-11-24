# esgf-mcp

Extensible MCP server for ESGF data discovery and access, built on `intake-esgf`.
Capabilities are plugins registered under the `esgf_mcp.plugins` entry-point group.

```
uv sync --extra dev
uv run esgf-mcp serve                          # stdio
uv run esgf-mcp serve --transport streamable-http
uv run pytest
```

The streamable-http transport binds to 127.0.0.1 by default and has no authentication yet.
Do not expose it beyond localhost until auth is added (MCP SDK v2 auth is OAuth-based:
`MCPServer(auth=AuthSettings(...), token_verifier=...)`).
