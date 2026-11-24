import argparse

from mcp.server.mcpserver import MCPServer

from esgf_mcp.config import Settings
from esgf_mcp.core import catalog
from esgf_mcp.plugins import load_plugins


def create_server(settings: Settings | None = None) -> MCPServer:
    settings = settings or Settings()
    catalog.preload()
    server = MCPServer("esgf-mcp")
    load_plugins(server, settings)
    return server


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="esgf-mcp")
    sub = parser.add_subparsers(dest="cmd", required=True)
    serve = sub.add_parser("serve", help="run the MCP server")
    serve.add_argument(
        "--transport", choices=["stdio", "streamable-http"], default="stdio"
    )
    serve.add_argument("--host", default="127.0.0.1", help="streamable-http only")
    serve.add_argument("--port", type=int, default=8000, help="streamable-http only")
    args = parser.parse_args(argv)
    if args.cmd == "serve":
        server = create_server()
        if args.transport == "stdio":
            server.run(transport="stdio")
        else:
            server.run(transport=args.transport, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
