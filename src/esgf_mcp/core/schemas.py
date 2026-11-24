from typing import Literal

from pydantic import BaseModel

Facets = dict[str, str | int | list[str | int]]
ScriptKind = Literal["intake_esgf", "https", "globus_cli", "stream"]


class GlobusSource(BaseModel):
    collection: str
    path: str


class PlanFile(BaseModel):
    dataset: str
    path: str
    size: int | None
    checksum_type: str | None
    checksum: str | None
    https: list[str]
    globus: list[GlobusSource]
    opendap: list[str]


class DownloadPlan(BaseModel):
    project: str
    facets: Facets
    total_files: int
    total_bytes: int
    files: list[PlanFile]
    warnings: list[str]
