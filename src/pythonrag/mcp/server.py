"""MCP server for PythonRAG."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

from pythonrag.mcp.tools import MCPTools
from pythonrag.storage.neo4j_client import Neo4jClient
from pythonrag.storage.repo_manager import RepoManager
from pythonrag.utils.config import get_config

logger = logging.getLogger(__name__)


class PythonRAGServer:
    """MCP server for PythonRAG.

    This server exposes PythonRAG functionality through the MCP protocol,
    allowing AI assistants to interact with the code knowledge graph.
    """

    def __init__(
        self,
        neo4j_client: Neo4jClient | None = None,
        repo_manager: RepoManager | None = None,
    ) -> None:
        self._config = get_config()
        self._client = neo4j_client
        self._repo_manager = repo_manager
        self._tools: MCPTools | None = None
        self._server: Server | None = None

    def _ensure_initialized(self) -> None:
        """Ensure the server is initialized."""
        if self._client is None:
            self._client = Neo4jClient(config=self._config)
            self._client.connect()

        if self._repo_manager is None:
            self._repo_manager = RepoManager(self._config.data_dir)

        if self._tools is None:
            self._tools = MCPTools(self._client, self._repo_manager)

        if self._server is None:
            self._server = Server(self._config.mcp_server_name)
            self._setup_handlers()

    def _setup_handlers(self) -> None:
        """Set up MCP server handlers."""
        @self._server.list_tools()
        async def list_tools() -> list[Tool]:
            self._ensure_initialized()
            return self._tools.get_tool_definitions()

        @self._server.call_tool()
        async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
            self._ensure_initialized()

            tool_handlers = {
                "list_repos": self._tools.list_repos,
                "analyze_repo": self._tools.analyze_repo,
                "search_code": self._tools.search_code,
                "get_call_graph": self._tools.get_call_graph,
                "get_class_hierarchy": self._tools.get_class_hierarchy,
                "get_metaclass_info": self._tools.get_metaclass_info,
                "find_community": self._tools.find_community,
                "trace_execution": self._tools.trace_execution,
                "analyze_impact": self._tools.analyze_impact,
                "check_quality": self._tools.check_quality,
                "get_context": self._tools.get_context,
            }

            handler = tool_handlers.get(name)
            if handler is None:
                return [TextContent(
                    type="text",
                    text=f"Unknown tool: {name}",
                )]

            try:
                return await handler(arguments)
            except Exception as e:
                logger.error(f"Tool {name} failed: {e}")
                return [TextContent(
                    type="text",
                    text=f"Error: {e}",
                )]

    async def run(self) -> None:
        """Run the MCP server using stdio transport."""
        self._ensure_initialized()

        async with stdio_server() as (read_stream, write_stream):
            await self._server.run(
                read_stream,
                write_stream,
                self._server.create_initialization_options(),
            )

    def run_sync(self) -> None:
        """Run the MCP server synchronously."""
        asyncio.run(self.run())

    def close(self) -> None:
        """Close the server and cleanup resources."""
        if self._client:
            self._client.close()


def main() -> None:
    """Main entry point for the MCP server."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    server = PythonRAGServer()
    try:
        server.run_sync()
    finally:
        server.close()


if __name__ == "__main__":
    main()
