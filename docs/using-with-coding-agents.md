# Using esgf-mcp with a coding agent

esgf-mcp lets an agent find ESGF data and produce scripts that fetch it. The server only
searches and plans. The agent runs the generated script on your machine, so downloads happen
locally and Globus credentials never reach the server.

## 1. Install

```bash
cd /path/to/esgf-mcp
uv sync --extra dev          # includes globus-cli for the Globus tests
uv run esgf-mcp serve --help
```

Python 3.12 or newer. intake-esgf comes from the maintainer's fork (see `pyproject.toml`), so
the machine needs an SSH key with access to that repository.

## 2. Register the server

### Claude Code (stdio)

```bash
claude mcp add esgf -- uv run --project /path/to/esgf-mcp esgf-mcp serve
claude mcp list              # esgf should show as connected
```

To share it with a project, put this in `.mcp.json` at the project root:

```json
{
  "mcpServers": {
    "esgf": {
      "command": "uv",
      "args": ["run", "--project", "/path/to/esgf-mcp", "esgf-mcp", "serve"],
      "env": { "ESGF_MCP_DEFAULT_PROJECT": "CMIP6" }
    }
  }
}
```

### Other agents

Any client that can launch a stdio MCP server accepts the same `command` and `args`. For a
client that only speaks HTTP, run `uv run esgf-mcp serve --transport streamable-http` and point it
at `http://127.0.0.1:8000/mcp`. The HTTP transport has no authentication yet, so keep it on
localhost.

### Settings (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `ESGF_MCP_DEFAULT_PROJECT` | `CMIP6` | Project used when none is given |
| `ESGF_MCP_MAX_SEARCH_ROWS` | `200` | Rows returned by search and plan tools |
| `ESGF_MCP_SEARCH_TIMEOUT` | `150` | Seconds a tool waits for an index query |
| `ESGF_MCP_MAX_CONCURRENT_SEARCHES` | `2` | Index queries running at once |
| `ESGF_MCP_GLOBUS_ALLOW_COLLECTIONS` | `[]` | JSON list of Globus collection UUIDs to keep even though intake-esgf blacklists them (testing only) |

## 3. Tools

| Tool | Use |
|---|---|
| `list_projects` | Supported projects and their facet names. Instant. |
| `list_facet_values` | Valid values of a facet, given filters. Filters are required. |
| `find_variables` | Look up variables by name or description (CMIP6, obs4MIPs). |
| `search_datasets` | Search the indices. |
| `plan_download` | Files, sizes, checksums and sources for a search. Moves no data. |
| `generate_script` | Script to run locally: `https`, `globus_cli`, `intake_esgf` or `stream`. |

Facets are a JSON object, for example `{"variable_id": "tas", "source_id": "CESM2"}`. Values may be
lists. Project names are case-insensitive.

## 4. Smoke tests

Paste these prompts into the agent one at a time. The queries are small and were checked
against the live indices. A good run uses the tools named; if the agent answers from memory
instead, ask it to use the esgf tools.

### A. Discovery

> Using the esgf tools, list the projects available and the facets for obs4MIPs.

Expect: `list_projects` output including CMIP6, CMIP7, input4MIPs and obs4MIPs.

> What obs4MIPs datasets exist from institution DOE-ARM for variable tas?

Expect: a `search_datasets` call, and one dataset, `ARMBE-atm-c1-1-8`, 1-hourly, site US-ARM-SGP.

### B. Planning (no data moves)

> Plan a download of obs4MIPs DOE-ARM `tas` from source ARMBE-atm-c1-1-8. How big is it and
> where would the files come from?

Expect: 11 files, about 14 MB, with HTTPS, Globus and OPeNDAP sources, no warnings.

### C. Each script kind

Ask for the script, read it, then ask the agent to run it. Use a scratch directory.

**HTTPS**

> Generate an https script for that dataset and run it into `./esgf-test-https`.

Expect: 11 files under `esgf-test-https/obs4MIPs/...`, a final line `11/11 files ok`, exit
code 0. Running it again should skip the files already verified.

**Streaming (no download)**

> Generate a stream script for that dataset, run it, and open the first link with xarray.

Expect: 11 OPeNDAP links printed, nothing written to disk, and a dataset of 8,760 hourly
steps for one year of `tas` (units K).

**intake-esgf** (needs `pip install intake-esgf`, from the fork)

> Generate an intake_esgf script for that dataset and run it.

Expect: files in the intake-esgf cache and their paths printed.

**Globus CLI** (needs Globus Connect Personal running, `globus login` done, and your
collection UUID)

> Generate a globus_cli script for that dataset to my collection `<UUID>` at `/~/esgf-test-cli`
> and run it.

Expect: a task id, then `globus task wait <id>` reports `SUCCEEDED` with 11 files. The script
creates the destination first and stops if it cannot.

**Globus through intake-esgf**

> Generate an intake_esgf script for that dataset with globus_endpoint `<UUID>` and destination
> `/~/esgf-test-intake`.

Expect: the script points the intake-esgf cache at `~/esgf-test-intake` and blocks until the
transfer finishes.

### D. Globus from the ORNL collection

intake-esgf blacklists the ORNL ESGF Data Node collection, so ORNL-only data has no Globus source by
default. To test it, add this to the server's `env` and restart the agent session:

```json
"ESGF_MCP_GLOBUS_ALLOW_COLLECTIONS": "[\"dea29ae8-bb92-4c63-bdbc-260522c92fe8\"]"
```

> Generate a globus_cli script for input4MIPs, institution CR, source CR-CMIP-1-0-0, variable
> c2f6, frequency mon, to my collection at `/~/esgf-test-ornl`.

Expect: 9 files, about 9.1 MB, in one Globus task.

### E. Error handling

> Generate a globus_cli script for obs4MIPs DOE-ARM tas without giving a destination collection.

Expect: a clear error that `globus_endpoint` is required, not a generic failure.

> Plan a download for CMIP6 with variable tas and nothing else.

Expect: a timeout message telling the agent to add more filters (about 150 s), not a hang.

## 5. What to check when it goes wrong

| Symptom | Cause and fix |
|---|---|
| `claude mcp list` shows the server failing | Run `uv run esgf-mcp serve` by hand and read the error. |
| Tool says "Error executing tool" with no detail | An unexpected exception. Expected errors (bad project, missing endpoint, timeout) show their message. |
| Search times out | The query is too broad. Add `source_id`, `experiment_id`, `member_id`, `frequency`. |
| Globus: `PERMISSION_DENIED` creating a folder | Globus Connect Personal refuses hidden directories such as `~/.esgf`. Use a non-hidden destination. |
| Globus task stays `ACTIVE` with faults | Globus keeps retrying. Check the task with `globus task show <id>` and that your collection is online. Cancel with `globus task cancel <id>`. |
| HTTPS download is short or fails | The ORNL node sometimes closes responses early. The script resumes automatically. Re-run it if files remain. |
| `cmip7` returns nothing | Use the tool's project normalization; the index itself matches `CMIP7` exactly. |

## 6. Safety notes for agents

- Read a generated script before running it. It writes files and, for Globus, starts transfers.
- Use a scratch destination for tests and delete it afterwards.
- Never paste Globus tokens or credentials into a prompt. Authentication happens in your own
  terminal (`globus login`, or intake-esgf's first-run prompt).
- Large plans: check `total_bytes` from `plan_download` before running anything.

## 7. Automated checks

```bash
uv run pytest                 # offline: includes generate_script through the server for every kind
uv run pytest -m network      # live index queries
```
