from typing import Any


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
