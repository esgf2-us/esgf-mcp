import signal
from typing import Any

from esgf_mcp.core.schemas import Facets


def preload() -> None:
    """Import intake-esgf now, on the main thread, leaving SIGINT as it was.

    intake-esgf installs a SIGINT handler at import time (``base.py``), which
    raises ValueError off the main thread (tools run in worker threads) and
    would otherwise replace the host process's Ctrl-C handling.
    """
    previous = signal.getsignal(signal.SIGINT)
    try:
        import intake_esgf  # noqa: F401
    finally:
        signal.signal(signal.SIGINT, previous)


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


def file_infos(
    project: str, facets: Facets, allow_collections: tuple[str, ...] = ()
) -> list[dict[str, Any]]:
    """Return normalized per-file records for everything matching the search.

    This is the only place the planner touches intake-esgf internals
    (``base.get_globus_endpoints``, and ``_get_file_info`` on releases that lack
    the public ``ESGFCatalog.file_info``). It queries the indices and needs no
    Globus authorization. Each record has the keys: key, path, size,
    checksum_type, checksum, checksum_hex (plain digest, when intake-esgf
    provides it), HTTPServer, OPENDAP, Globus. Globus links on
    endpoints that intake-esgf blacklists are dropped, except those listed in
    ``allow_collections``.
    """
    from intake_esgf import ESGFCatalog, base

    cat = ESGFCatalog().search(quiet=True, project=project, **facets)
    records = []
    get_info = getattr(cat, "file_info", None) or cat._get_file_info
    for info in get_info(quiet=True):
        try:
            allowed = set(base.get_globus_endpoints(info))
        except ValueError:
            allowed = set()
        allowed |= set(allow_collections)
        records.append(
            {
                "key": info["key"],
                "path": info["path"],
                "size": info.get("size"),
                "checksum_type": info.get("checksum_type"),
                "checksum": info.get("checksum"),
                "checksum_hex": info.get("checksum_hex"),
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


def _canonical_project(key: str, project: Any) -> str:
    # The index matches project names case-sensitively; intake-esgf's registry
    # is keyed by the lowercased value.
    return key.upper() if "-" in key else type(project).__name__


def normalize_project(name: str) -> str:
    """Map any-case project input to the name the indices expect."""
    from intake_esgf.projects import projects

    key = name.strip().lower()
    if key not in projects:
        supported = ", ".join(_canonical_project(k, v) for k, v in projects.items())
        raise ValueError(f"unknown project {name!r}; supported: {supported}")
    return _canonical_project(key, projects[key])


def project_infos() -> list[dict[str, Any]]:
    """Static facet metadata for every project intake-esgf supports (no network)."""
    from intake_esgf.projects import projects

    return [
        {
            "name": _canonical_project(key, proj),
            "facets": list(proj.facets),
            "master_id_facets": proj.master_id_facets(),
            "variable_facet": proj.variable_facet(),
            "model_facet": proj.model_facet(),
        }
        for key, proj in projects.items()
    ]


def facet_values(
    project: str, filters: Facets, facet: str, max_values: int
) -> dict[str, Any]:
    """Distinct values (with dataset counts) of one facet among matching datasets."""
    from intake_esgf import ESGFCatalog

    df = ESGFCatalog().search(quiet=True, project=project, **filters).df
    if facet not in df.columns:
        raise ValueError(
            f"facet {facet!r} cannot be listed for {project}; "
            f"available: {', '.join(df.columns)}"
        )
    counts = df[facet].astype(str).value_counts()
    return {
        "project": project,
        "facet": facet,
        "datasets_matched": len(df),
        "distinct_values": len(counts),
        "truncated": len(counts) > max_values,
        "values": [
            {"value": value, "datasets": int(n)}
            for value, n in counts.head(max_values).items()
        ],
    }


def variables(query: str, project: str, max_rows: int) -> dict[str, Any]:
    """Look up variables by name/description (intake-esgf ``variable_info``)."""
    from intake_esgf.core.globus import variable_info

    try:
        df = variable_info(query, project=project)
    except AssertionError:  # raised by intake-esgf for projects it cannot look up
        raise ValueError(f"variable lookup is not supported for {project}") from None
    return {
        "project": project,
        "total": len(df),
        "truncated": len(df) > max_rows,
        "variables": df.reset_index().head(max_rows).astype(str).to_dict("records"),
    }
