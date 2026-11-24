import argparse

from mcp.server.fastmcp import FastMCP

from esgf_mcp.config import Settings
from esgf_mcp.plugins import load_plugins


def create_server(settings: Settings | None = None) -> FastMCP:
    settings = settings or Settings()
    server = FastMCP("esgf-mcp")
    load_plugins(server, settings)
    return server


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="esgf-mcp")
    sub = parser.add_subparsers(dest="cmd", required=True)
    serve = sub.add_parser("serve", help="run the MCP server")
    serve.add_argument(
        "--transport", choices=["stdio", "streamable-http"], default="stdio"
    )
    args = parser.parse_args(argv)
    if args.cmd == "serve":
        create_server().run(transport=args.transport)


if __name__ == "__main__":
    main()
