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

## Tools

- `list_projects`: supported projects and their facet names (instant, no network).
- `list_facet_values`: discover valid values of a facet given filters (filters required; broad queries are slow).
- `find_variables`: look up variables by name or description (CMIP6, obs4MIPs).
- `search_datasets`: search the ESGF indices.
- `plan_download`: resolve matching files (sizes, checksums, HTTPS/Globus/OPeNDAP sources) without moving data.
- `generate_script`: template a download script (`https`, `globus_cli`, `stream`, `intake_esgf`) to run on the user's machine.
  The server never downloads data or holds Globus credentials.

Project names are case-insensitive (`cmip7` works). Index queries are capped by
`ESGF_MCP_SEARCH_TIMEOUT` (default 150 s) and `ESGF_MCP_MAX_CONCURRENT_SEARCHES` (default 2).

Development tracks `main` of the maintainer's intake-esgf fork,
`jitendra-kumar/intake-esgf` (see `[tool.uv.sources]`; update with
`uv lock --upgrade-package intake-esgf`). Requests for intake-esgf are in
`docs/upstream-requests.md`.

To use the server from a coding agent and run the smoke tests, see
`docs/using-with-coding-agents.md`.

Live-index tests: `uv run pytest -m network`.

## Testing against blacklisted Globus collections

intake-esgf drops some Globus collections (for example the ORNL ESGF Data Node). Set
`ESGF_MCP_GLOBUS_ALLOW_COLLECTIONS='["<uuid>"]'` to keep them in plans and `globus_cli` scripts.
The generated `intake_esgf` script still applies intake-esgf's own filter.
