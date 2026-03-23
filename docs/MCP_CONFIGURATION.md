# MCP Configuration Guide

This guide explains how to configure PythonRAG's MCP server for AI assistants.

## What is MCP?

MCP (Model Context Protocol) is a protocol that allows AI assistants to interact with external tools. PythonRAG provides an MCP server that exposes code analysis capabilities.

## Prerequisites

1. **Neo4j running** - See [NEO4J_SETUP.md](NEO4J_SETUP.md)
2. **PythonRAG installed** - `pip install -e .`

## Testing MCP Server

### Test 1: Basic CLI Commands (No Neo4j needed)

```powershell
# Analyze test projects
pythonrag analyze E:\Code\GitNexus\PythonRAG\test_projects --verbose

# Search code
pythonrag search "class" E:\Code\GitNexus\PythonRAG\test_projects

# View call graph
pythonrag calls main E:\Code\GitNexus\PythonRAG\test_projects

# View class hierarchy
pythonrag hierarchy Animal E:\Code\GitNexus\PythonRAG\test_projects

# Quality check
pythonrag quality E:\Code\GitNexus\PythonRAG\test_projects\python3_style.py
```

### Test 2: MCP Server (Requires Neo4j)

```powershell
# Start Neo4j first
docker run -d -p 7474:7474 -p 7687:7687 -e NEO4J_AUTH=neo4j/password123 neo4j:latest

# Initialize connection
pythonrag init --uri bolt://localhost:7687 --user neo4j
# Password: password123

# Check status
pythonrag status

# Start MCP server
pythonrag serve
```

The server will wait for input (this is expected - it uses stdio protocol).

## Configuring AI Assistants

### Claude Desktop

1. Open Claude Desktop settings
2. Navigate to Developer → Edit Config
3. Add PythonRAG to `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "pythonrag": {
      "command": "python",
      "args": ["-m", "pythonrag.mcp.server"],
      "cwd": "E:\\Code\\GitNexus\\PythonRAG"
    }
  }
}
```

Or if installed via pip:

```json
{
  "mcpServers": {
    "pythonrag": {
      "command": "pythonrag",
      "args": ["serve"]
    }
  }
}
```

4. Restart Claude Desktop
5. Look for the 🔌 icon in the chat interface

### Cursor IDE

1. Open Settings → MCP
2. Add new server:

```json
{
  "mcpServers": {
    "pythonrag": {
      "command": "pythonrag",
      "args": ["serve"]
    }
  }
}
```

### Other MCP Clients

For any MCP-compatible client, use:

- **Command**: `pythonrag serve`
- **Protocol**: stdio

## Available MCP Tools

Once connected, AI assistants can use these tools:

| Tool | Description | Example |
|------|-------------|---------|
| `list_repos` | List analyzed repositories | "Show me all analyzed repos" |
| `analyze_repo` | Analyze a repository | "Analyze /path/to/project" |
| `search_code` | Search code | "Search for 'database' in my project" |
| `get_call_graph` | Get function call graph | "Show me who calls process_data" |
| `get_class_hierarchy` | Get class hierarchy | "Show the inheritance of Animal class" |
| `get_metaclass_info` | Get metaclass information | "What metaclasses are used?" |
| `find_community` | Find code communities | "Find related code modules" |
| `trace_execution` | Trace execution flow | "Trace from main()" |
| `analyze_impact` | Analyze change impact | "What if I change User class?" |
| `check_quality` | Check code quality | "Check quality of utils.py" |
| `get_context` | Get code context | "Get context around line 50" |

## Testing with AI Assistant

Once configured, you can ask the AI assistant:

```
"Analyze my project at E:\Code\MyProject"
"Search for 'database' in my code"
"Show me the call graph for main function"
"What classes inherit from Animal?"
"Check code quality of main.py"
```

## Troubleshooting

### MCP server not appearing in Claude

1. Check the config file path is correct
2. Ensure Python path is correct
3. Check Neo4j is running
4. Restart Claude Desktop

### "Connection refused" errors

1. Verify Neo4j is running: `docker ps`
2. Check ports 7474/7687 are available
3. Run `pythonrag status` to verify connection

### Python not found

Use full Python path in config:

```json
{
  "command": "E:\\Software\\Python312\\python.exe",
  "args": ["-m", "pythonrag.mcp.server"]
}
```

## Manual MCP Testing

You can test MCP tools manually using JSON-RPC:

```powershell
# Start server
pythonrag serve

# In another terminal, send a request (example):
echo '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | pythonrag serve
```
