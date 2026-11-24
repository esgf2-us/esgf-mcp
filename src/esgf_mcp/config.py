from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Server settings, read from ``ESGF_MCP_*`` environment variables."""

    model_config = SettingsConfigDict(env_prefix="ESGF_MCP_")

    # Plugin entry-point names to load. Empty means load every installed plugin.
    plugins: list[str] = []
    default_project: str = "CMIP6"
    max_search_rows: int = 200
    # Required for the streamable-http transport.
    http_token: str | None = None
