from typing import Any

from esgf_mcp.core.schemas import Facets


def search(project: str, facets: dict[str, Any], max_rows: int) -> dict[str, Any]:
    """Run an intake-esgf search and return a JSON-serializable summary.

    Synchronous and blocking; callers should run it in a worker thread.
    """
    from intake_esgf import ESGFCatalog

    cat = ESGFCatalog().search(quiet=True, project=project, **facets)
    df = cat.df
    return {
        "project": project,
        "total": len(df),
        "truncated": len(df) > max_rows,
        "columns": list(df.columns),
        "rows": df.head(max_rows).astype(str).to_dict(orient="records"),
    }


def file_infos(project: str, facets: Facets) -> list[dict[str, Any]]:
    """Return normalized per-file records for everything matching the search.

    This is the only place the planner touches intake-esgf internals
    (``_get_file_info``, ``base.get_globus_endpoints``). It queries the indices
    and needs no Globus authorization. Each record has the keys: key, path,
    size, checksum_type, checksum, HTTPServer, OPENDAP, Globus. Globus links on
    endpoints that intake-esgf blacklists are dropped.
    """
    from intake_esgf import ESGFCatalog, base

    cat = ESGFCatalog().search(quiet=True, project=project, **facets)
    records = []
    for info in cat._get_file_info(quiet=True):
        try:
            allowed = set(base.get_globus_endpoints(info))
        except ValueError:
            allowed = set()
        records.append(
            {
                "key": info["key"],
                "path": info["path"],
                "size": info.get("size"),
                "checksum_type": info.get("checksum_type"),
                "checksum": info.get("checksum"),
                "HTTPServer": info.get("HTTPServer", []),
                "OPENDAP": info.get("OPENDAP", []),
                "Globus": [
                    g
                    for g in info.get("Globus", [])
                    if any(f"{uuid}/" in g for uuid in allowed)
                ],
            }
        )
    return records
