# PythonRAG

A Python code knowledge graph tool for AI coding assistants via MCP protocol.

## Features

- Parse Python 2.7 and Python 3 code
- Build knowledge graph with Neo4j
- Hybrid search (BM25 + Vector)
- Code quality analysis
- MCP stdio protocol support
- Metaclass detection for both Python 2 and Python 3
- Call relationship analysis
- Inheritance hierarchy analysis
- Community detection

## Requirements

- **Python**: 3.10 or higher
- **Neo4j**: 5.0+ (optional, for MCP server)
- **OS**: Windows 10/11, Linux (Ubuntu 20.04+), macOS

## Installation

### Windows

```powershell
cd E:\Code\PythonRAG
python -m venv venv
.\venv\Scripts\Activate
pip install -e .
pythonrag --version
```

### Linux

```bash
cd ~/projects/PythonRAG
python3 -m venv venv
source venv/bin/activate
pip install -e .
pythonrag --version
```

## Quick Start (Without Neo4j)

Most CLI commands work without Neo4j:

```bash
pythonrag analyze /path/to/project --verbose
pythonrag search "function_name" /path/to/project
pythonrag calls main /path/to/project
pythonrag hierarchy User /path/to/project
pythonrag quality /path/to/file.py
```

## Neo4j Setup

The MCP server requires Neo4j for persistent graph storage.

**Quick Start:**
```bash
docker run -d -p 7474:7474 -p 7687:7687 -e NEO4J_AUTH=neo4j/password123 neo4j:latest
pythonrag init --uri bolt://localhost:7687 --user neo4j
```

👉 **See [docs/NEO4J_SETUP.md](docs/NEO4J_SETUP.md) for detailed installation instructions.**

## Usage

### Analyze Codebase

```bash
pythonrag analyze .
pythonrag analyze /path/to/project --verbose
pythonrag analyze . --quality
```

### Search Code

```bash
pythonrag search "function_name" /path/to/project
pythonrag search "database" . --top-k 5
```

### Call Graph

```bash
pythonrag calls main /path/to/project
pythonrag calls process_data . --depth 5
```

### Class Hierarchy

```bash
pythonrag hierarchy User /path/to/project
```

### Code Quality

```bash
pythonrag quality /path/to/file.py
pythonrag quality file.py --severity error --severity warning
```

### MCP Server

```bash
pythonrag serve
```

Note: The MCP server uses stdio protocol for AI assistant integration.

👉 **See [docs/MCP_CONFIGURATION.md](docs/MCP_CONFIGURATION.md) for AI assistant setup.**

## MCP Tools

| Tool | Description |
|------|-------------|
| `list_repos` | List analyzed repositories |
| `analyze_repo` | Analyze a repository |
| `search_code` | Search code |
| `get_call_graph` | Get function call graph |
| `get_class_hierarchy` | Get class hierarchy |
| `get_metaclass_info` | Get metaclass information |
| `find_community` | Find code communities |
| `trace_execution` | Trace execution flow |
| `analyze_impact` | Analyze change impact |
| `check_quality` | Check code quality |
| `get_context` | Get code context |

## Project Structure

```
PythonRAG/
├── src/pythonrag/
│   ├── cli.py              # CLI entry point
│   ├── core/
│   │   ├── parser/         # Parsers (version detection, AST)
│   │   ├── analysis/       # Analyzers (call, heritage, import)
│   │   ├── search/         # Search engines (BM25, vector, hybrid)
│   │   └── quality/        # Quality analysis
│   ├── storage/            # Storage (Neo4j client)
│   ├── mcp/                # MCP server
│   └── utils/              # Utilities
├── tests/                  # Test files
├── docs/                   # Documentation
├── pyproject.toml          # Project config
└── README.md
```

## Development

```bash
pip install -e ".[dev]"
python -m pytest tests/ -v
```

## License

MIT
