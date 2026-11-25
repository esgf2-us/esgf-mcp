import re
from pathlib import PurePosixPath
from typing import Any

from esgf_mcp.core.schemas import DownloadPlan, Facets, GlobusSource, PlanFile

GLOBUS_URI = re.compile(r"globus:/*([a-z0-9\-]+)/(.*)")


def _safe_relative(path: str) -> bool:
    p = PurePosixPath(path)
    return bool(path) and not p.is_absolute() and ".." not in p.parts


def _normalize_checksum(
    ctype: str | None, value: str | None, hex_digest: str | None = None
) -> tuple[str | None, str | None]:
    """Return (algorithm, plain hex digest).

    Newer intake-esgf supplies the plain digest as ``checksum_hex``. Older
    releases give a hex multihash with no type for STAC records; unwrap sha2-256
    (0x12 0x20).
    """
    if hex_digest and ctype:
        return ctype.upper(), hex_digest
    if value and not ctype and len(value) == 68 and value.startswith("1220"):
        return "SHA256", value[4:]
    return ctype, value


def _order_urls(urls: list[str]) -> list[str]:
    """Dedupe, trying https:// before plain http://."""
    unique = list(dict.fromkeys(urls))
    return sorted(unique, key=lambda u: not u.startswith("https://"))


def build_plan(project: str, facets: Facets, infos: list[dict[str, Any]]) -> DownloadPlan:
    """Turn normalized file records (see ``catalog.file_infos``) into a plan.

    Files whose index path could escape the destination directory are dropped
    with a warning, since the generated scripts join it onto a user path.
    """
    files: list[PlanFile] = []
    warnings: list[str] = []
    for info in infos:
        path = PurePosixPath(str(info["path"])).as_posix()
        if not _safe_relative(path):
            warnings.append(f"skipped file with unsafe path: {path!r}")
            continue
        globus = []
        for uri in info.get("Globus", []):
            m = GLOBUS_URI.search(uri)
            if m:
                globus.append(GlobusSource(collection=m.group(1), path=m.group(2)))
        ctype, checksum = _normalize_checksum(
            info.get("checksum_type"), info.get("checksum"), info.get("checksum_hex")
        )
        file = PlanFile(
            dataset=str(info["key"]),
            path=path,
            size=int(info["size"]) if info.get("size") is not None else None,
            checksum_type=ctype,
            checksum=checksum,
            https=_order_urls(info.get("HTTPServer", [])),
            globus=globus,
            opendap=_order_urls(info.get("OPENDAP", [])),
        )
        if checksum and not ctype:
            warnings.append(f"unrecognized checksum format, will not verify {path}")
        if not file.https and not file.globus:
            warnings.append(f"no HTTPS or Globus source for {path}")
        files.append(file)
    if not files:
        warnings.append("search matched no files")
    return DownloadPlan(
        project=project,
        facets=facets,
        total_files=len(files),
        total_bytes=sum(f.size or 0 for f in files),
        files=files,
        warnings=warnings,
    )
