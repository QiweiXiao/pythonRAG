"""CLI entry point for PythonRAG."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

import click
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.panel import Panel
from rich.tree import Tree

console = Console()


@click.group()
@click.version_option(version="0.1.0", prog_name="pythonrag")
def main() -> None:
    """PythonRAG - A Python code knowledge graph tool for AI coding assistants."""
    pass


@main.command()
@click.argument("path", type=click.Path(exists=True, path_type=Path))
@click.option("--name", "-n", help="Repository name", default=None)
@click.option("--verbose", "-v", is_flag=True, help="Verbose output")
@click.option("--quality", "-q", is_flag=True, help="Run quality analysis")
@click.option("--runtime-config", "-r", type=click.Path(exists=True, path_type=Path), 
              default=None, help="Path to runtime mapping config (TOML)")
@click.option("--enhanced", "-e", is_flag=True, default=True, 
              help="Use enhanced analysis with type resolution")
def analyze(path: Path, name: Optional[str], verbose: bool, quality: bool, 
            runtime_config: Optional[Path], enhanced: bool) -> None:
    """Analyze a Python codebase and build the knowledge graph.

    PATH is the root directory of the Python project to analyze.
    """
    from pythonrag.core.parser.ast_parser import ASTParser
    from pythonrag.core.analysis.call_analyzer import CallAnalyzer
    from pythonrag.core.analysis.heritage_analyzer import HeritageAnalyzer
    from pythonrag.core.analysis.import_analyzer import ImportAnalyzer
    from pythonrag.core.quality.analyzer import QualityAnalyzer as QA
    from pythonrag.utils.file_walker import FileWalker

    repo_name = name or path.name
    console.print(f"[bold blue]Analyzing repository:[/] {repo_name}")
    console.print(f"[dim]Path: {path}[/]")

    walker = FileWalker()
    parser = ASTParser()
    
    if enhanced:
        from pythonrag.core.analysis.enhanced_call_analyzer import EnhancedCallAnalyzer
        call_analyzer = EnhancedCallAnalyzer(
            enable_type_resolution=True,
            enable_docstring_inference=True,
            enable_runtime_mapping=True,
        )
        if runtime_config:
            call_analyzer.load_runtime_mapping(runtime_config)
        analyzer_type = "enhanced"
    else:
        call_analyzer = CallAnalyzer()
        analyzer_type = "basic"
    
    heritage_analyzer = HeritageAnalyzer()
    import_analyzer = ImportAnalyzer()
    quality_analyzer = QA() if quality else None

    console.print(f"[dim]Analyzer: {analyzer_type}[/]")

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Scanning files...", total=None)
        result = walker.scan_directory(path)
        progress.update(task, description=f"Found {result.python_files} Python files")

    if result.errors:
        console.print(f"[yellow]Warnings: {len(result.errors)} files skipped[/]")

    console.print(f"\n[bold]Files discovered:[/]")
    console.print(f"  Total files: {result.total_files}")
    console.print(f"  Python files: {result.python_files}")
    console.print(f"  Total size: {result.total_size:,} bytes")

    if verbose:
        table = Table(title="Python Files")
        table.add_column("Path", style="cyan")
        table.add_column("Size", justify="right")
        table.add_column("Hash", style="dim")

        for file_info in result.files[:20]:
            if file_info.is_python:
                table.add_row(
                    file_info.relative_path,
                    str(file_info.size),
                    file_info.hash[:8] + "...",
                )

        if result.python_files > 20:
            table.add_row("...", f"({result.python_files - 20} more)", "")

        console.print(table)

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Parsing files...", total=None)

        total_functions = 0
        total_classes = 0
        total_imports = 0
        total_calls = 0
        total_heritage = 0
        total_issues = 0
        total_type_hints = 0
        total_docstring_types = 0
        total_runtime_mappings = 0
        
        all_calls = []

        for file_info in result.files:
            if file_info.is_python:
                parse_result = parser.parse_file(file_info.path)
                total_functions += len(parse_result.functions)
                total_classes += len(parse_result.classes)
                total_imports += len(parse_result.imports)
                
                call_result = call_analyzer.analyze_parse_result(parse_result)
                total_calls += len(call_result.calls)
                
                if enhanced and hasattr(call_result, 'type_hints_found'):
                    total_type_hints += call_result.type_hints_found
                    total_docstring_types += call_result.docstring_types_found
                    total_runtime_mappings += getattr(call_result, 'runtime_mappings_used', 0)
                
                if verbose and len(call_result.calls) > 0:
                    all_calls.extend([
                        (file_info.relative_path, call) 
                        for call in call_result.calls[:5]
                    ])
                
                heritage_result = heritage_analyzer.analyze_parse_result(parse_result)
                total_heritage += len(heritage_result.relations)
                
                if quality_analyzer:
                    qa_result = quality_analyzer.analyze_file(file_info.path)
                    total_issues += len(qa_result.issues)

        progress.update(task, description="Parsing complete")

    console.print(f"\n[bold]Analysis results:[/]")
    console.print(f"  Functions: {total_functions}")
    console.print(f"  Classes: {total_classes}")
    console.print(f"  Imports: {total_imports}")
    console.print(f"  Call relationships: {total_calls}")
    console.print(f"  Inheritance relationships: {total_heritage}")
    
    if enhanced:
        console.print(f"\n[bold]Type resolution:[/]")
        console.print(f"  Type annotations: {total_type_hints}")
        console.print(f"  Docstring types: {total_docstring_types}")
        console.print(f"  Runtime mappings: {total_runtime_mappings}")
    
    if quality:
        console.print(f"\n[bold]Quality:[/]")
        console.print(f"  Issues: {total_issues}")
    
    if verbose and all_calls:
        console.print(f"\n[bold]Sample call relationships:[/]")
        call_table = Table()
        call_table.add_column("File", style="dim")
        call_table.add_column("Caller", style="cyan")
        call_table.add_column("→", justify="center")
        call_table.add_column("Callee", style="green")
        call_table.add_column("Via", style="yellow")
        call_table.add_column("Confidence", justify="right")
        
        for file_path, call in all_calls[:15]:
            callee_display = call.callee_qualified_name or call.callee_name
            resolved_via = getattr(call, 'resolved_via', 'direct')
            confidence = f"{call.confidence:.2f}" if hasattr(call, 'confidence') else "1.00"
            
            call_table.add_row(
                file_path,
                call.caller_name or "-",
                "→",
                callee_display,
                resolved_via,
                confidence,
            )
        
        console.print(call_table)


@main.command()
def repos() -> None:
    """List all analyzed repositories."""
    console.print("[bold]Analyzed Repositories[/]")
    console.print("[dim]No repositories analyzed yet.[/]")
    console.print("\nUse [cyan]pythonrag analyze <path>[/] to analyze a repository.")


@main.command()
@click.option("--uri", default="bolt://localhost:7687", help="Neo4j URI")
@click.option("--user", default="neo4j", help="Neo4j username")
@click.option("--password", prompt=True, hide_input=True, help="Neo4j password")
@click.option("--save", "-s", is_flag=True, default=True, help="Save credentials to .env file")
def init(uri: str, user: str, password: str, save: bool) -> None:
    """Initialize the Neo4j database schema."""
    from pythonrag.storage.neo4j_client import Neo4jClient

    console.print("[bold]Initializing Neo4j database...[/]")

    client = Neo4jClient(uri=uri, user=user, password=password)

    if not client.connect():
        console.print("[red]Failed to connect to Neo4j[/]")
        sys.exit(1)

    try:
        client.initialize_schema()
        console.print("[green]Database schema initialized successfully![/]")
        
        if save:
            env_path = Path(".env")
            env_content = f"""# PythonRAG Configuration
PYTHONRAG_NEO4J_URI={uri}
PYTHONRAG_NEO4J_USER={user}
PYTHONRAG_NEO4J_PASSWORD={password}
"""
            env_path.write_text(env_content, encoding="utf-8")
            console.print(f"[green]Credentials saved to {env_path.absolute()}[/]")
    except Exception as e:
        console.print(f"[red]Failed to initialize schema: {e}[/]")
        sys.exit(1)
    finally:
        client.close()


@main.command()
@click.option("--uri", default="bolt://localhost:7687", help="Neo4j URI")
def status(uri: str) -> None:
    """Check connection status to Neo4j."""
    from pythonrag.storage.neo4j_client import Neo4jClient
    from pythonrag.utils.config import get_config

    config = get_config()
    client = Neo4jClient(uri=uri, config=config)

    console.print("[bold]Connection Status[/]")

    if client.connect():
        info = client.get_connection_info()
        console.print(f"  [green]Connected[/] to {info.uri}")
        console.print(f"  Database: {info.database}")
        if info.server_version:
            console.print(f"  Server version: {info.server_version}")
        client.close()
    else:
        console.print(f"  [red]Not connected[/] to {uri}")
        console.print("\n[dim]Make sure Neo4j is running and credentials are correct.[/]")


@main.command()
def serve() -> None:
    """Start the MCP server."""
    from pythonrag.mcp.server import PythonRAGServer
    
    console.print("[bold]Starting MCP server...[/]")
    server = PythonRAGServer()
    try:
        server.run_sync()
    finally:
        server.close()


@main.command()
@click.argument("query")
@click.argument("path", type=click.Path(exists=True, path_type=Path), required=False)
@click.option("--top-k", "-k", default=10, help="Number of results")
@click.option("--hybrid", is_flag=True, help="Use hybrid search (BM25 + vector)")
def search(query: str, path: Optional[Path], top_k: int, hybrid: bool) -> None:
    """Search for code in the knowledge graph.

    QUERY is the search query string.
    
    PATH is optional path to search within.
    """
    from pythonrag.core.parser.ast_parser import ASTParser
    from pythonrag.core.search.bm25 import BM25Index
    from pythonrag.utils.file_walker import FileWalker
    
    console.print(f"[bold]Searching for:[/] {query}")
    
    if path is None:
        console.print("[yellow]No path specified. Use --path to specify a directory.[/]")
        return
    
    walker = FileWalker()
    parser = ASTParser()
    bm25 = BM25Index()
    
    scan_result = walker.scan_directory(path)
    
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Indexing files...", total=None)
        
        for file_info in scan_result.files:
            if file_info.is_python:
                parse_result = parser.parse_file(file_info.path)
                content = file_info.path.read_text(encoding="utf-8", errors="ignore")
                bm25.add_document(
                    doc_id=str(file_info.path),
                    content=content,
                    metadata={
                        "file": file_info.relative_path,
                        "functions": len(parse_result.functions),
                        "classes": len(parse_result.classes),
                    }
                )
        
        progress.update(task, description="Searching...")
    
    results = bm25.search(query, top_k=top_k)
    
    if not results:
        console.print("[yellow]No results found.[/]")
        return
    
    table = Table(title=f"Search Results ({len(results)} found)")
    table.add_column("Score", justify="right", style="green")
    table.add_column("File", style="cyan")
    table.add_column("Functions", justify="right")
    table.add_column("Classes", justify="right")
    
    for result in results:
        table.add_row(
            f"{result.score:.3f}",
            result.metadata.get("file", "unknown"),
            str(result.metadata.get("functions", 0)),
            str(result.metadata.get("classes", 0)),
        )
    
    console.print(table)


@main.command()
@click.argument("function_name")
@click.argument("path", type=click.Path(exists=True, path_type=Path), required=False)
@click.option("--depth", "-d", default=3, help="Maximum depth")
def calls(function_name: str, path: Optional[Path], depth: int) -> None:
    """Show the call graph for a function.

    FUNCTION_NAME is the name or qualified name of the function.
    
    PATH is optional path to analyze.
    """
    from pythonrag.core.parser.ast_parser import ASTParser
    from pythonrag.core.analysis.call_analyzer import CallAnalyzer
    from pythonrag.utils.file_walker import FileWalker
    
    console.print(f"[bold]Call graph for:[/] {function_name}")
    console.print(f"[dim]Depth: {depth}[/]")
    
    if path is None:
        console.print("[yellow]No path specified. Use --path to specify a directory.[/]")
        return
    
    walker = FileWalker()
    parser = ASTParser()
    analyzer = CallAnalyzer()
    
    scan_result = walker.scan_directory(path)
    
    all_calls = []
    for file_info in scan_result.files:
        if file_info.is_python:
            parse_result = parser.parse_file(file_info.path)
            call_result = analyzer.analyze_parse_result(parse_result)
            all_calls.extend(call_result.calls)
    
    callers = [c for c in all_calls if c.callee_name == function_name]
    callees = [c for c in all_calls if c.caller_name == function_name]
    
    tree = Tree(f"[bold]{function_name}[/]")
    
    callers_branch = tree.add("[cyan]Called by[/]")
    for c in callers[:10]:
        callers_branch.add(f"{c.caller_name} (line {c.line_number})")
    if len(callers) > 10:
        callers_branch.add(f"... and {len(callers) - 10} more")
    
    callees_branch = tree.add("[green]Calls[/]")
    for c in callees[:10]:
        callees_branch.add(f"{c.callee_name} (line {c.line_number})")
    if len(callees) > 10:
        callees_branch.add(f"... and {len(callees) - 10} more")
    
    console.print(tree)


@main.command()
@click.argument("class_name")
@click.argument("path", type=click.Path(exists=True, path_type=Path), required=False)
def hierarchy(class_name: str, path: Optional[Path]) -> None:
    """Show the class hierarchy.

    CLASS_NAME is the name or qualified name of the class.
    
    PATH is optional path to analyze.
    """
    from pythonrag.core.parser.ast_parser import ASTParser
    from pythonrag.core.analysis.heritage_analyzer import HeritageAnalyzer
    from pythonrag.utils.file_walker import FileWalker
    
    console.print(f"[bold]Class hierarchy for:[/] {class_name}")
    
    if path is None:
        console.print("[yellow]No path specified. Use --path to specify a directory.[/]")
        return
    
    walker = FileWalker()
    parser = ASTParser()
    analyzer = HeritageAnalyzer()
    
    scan_result = walker.scan_directory(path)
    
    all_relations = []
    for file_info in scan_result.files:
        if file_info.is_python:
            parse_result = parser.parse_file(file_info.path)
            heritage_result = analyzer.analyze_parse_result(parse_result)
            all_relations.extend(heritage_result.relations)
    
    parents = [r for r in all_relations if r.child_name == class_name]
    children = [r for r in all_relations if r.parent_name == class_name]
    
    tree = Tree(f"[bold]{class_name}[/]")
    
    parents_branch = tree.add("[cyan]Extends[/]")
    for r in parents:
        parents_branch.add(f"{r.parent_name}")
    if not parents:
        parents_branch.add("[dim]None[/]")
    
    children_branch = tree.add("[green]Extended by[/]")
    for r in children[:10]:
        children_branch.add(f"{r.child_name}")
    if len(children) > 10:
        children_branch.add(f"... and {len(children) - 10} more")
    if not children:
        children_branch.add("[dim]None[/]")
    
    console.print(tree)


@main.command()
@click.argument("file_path", type=click.Path(exists=True, path_type=Path))
@click.option("--severity", "-s", multiple=True, 
              type=click.Choice(["error", "warning", "info", "hint"]),
              default=["error", "warning", "info", "hint"],
              help="Filter by severity")
def quality(file_path: Path, severity: list[str]) -> None:
    """Check code quality for a file.

    FILE_PATH is the path to the Python file to check.
    """
    from pythonrag.core.quality.analyzer import QualityAnalyzer
    from pythonrag.core.quality.rules import Severity
    
    console.print(f"[bold]Quality check for:[/] {file_path}")
    
    severity_set = {
        Severity.ERROR if s == "error" else
        Severity.WARNING if s == "warning" else
        Severity.INFO if s == "info" else
        Severity.HINT
        for s in severity
    }
    
    analyzer = QualityAnalyzer(enabled_severities=severity_set)
    result = analyzer.analyze_file(file_path)
    
    console.print(f"\n[bold]Score:[/] {result.score:.1f}/100")
    console.print(f"[bold]Issues:[/] {len(result.issues)}")
    
    if result.issues:
        table = Table(title="Issues")
        table.add_column("Severity", style="bold")
        table.add_column("Line", justify="right")
        table.add_column("Rule", style="cyan")
        table.add_column("Message")
        
        severity_colors = {
            Severity.ERROR: "red",
            Severity.WARNING: "yellow",
            Severity.INFO: "blue",
            Severity.HINT: "dim",
        }
        
        for issue in result.issues:
            color = severity_colors.get(issue.severity, "white")
            table.add_row(
                f"[{color}]{issue.severity.value}[/{color}]",
                str(issue.line),
                issue.rule_id,
                issue.message,
            )
        
        console.print(table)


if __name__ == "__main__":
    main()
