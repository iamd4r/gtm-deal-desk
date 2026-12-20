"""Absolute-path entry point for desktop MCP clients."""
from desk.mcp_server import server

if __name__ == "__main__":
    server.run(transport="stdio")
