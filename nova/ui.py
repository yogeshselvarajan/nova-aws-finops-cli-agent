from __future__ import annotations

import sys
from typing import Any

try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table
    from rich.text import Text

    _RICH = True
except ImportError:
    _RICH = False


class StreamHandler:
    """Streams agent text to stdout and annotates tool invocation events inline."""

    def __init__(self, show_tool_calls: bool = True) -> None:
        self._show_tools = show_tool_calls
        self._active_tool: str | None = None

    def __call__(self, **kwargs: Any) -> None:
        if "data" in kwargs:
            chunk = kwargs["data"]
            if chunk:
                sys.stdout.write(chunk)
                sys.stdout.flush()

        if self._show_tools and "current_tool_use" in kwargs:
            tool_info = kwargs["current_tool_use"]
            name = tool_info.get("name") if isinstance(tool_info, dict) else None
            if name and name != self._active_tool:
                self._active_tool = name
                sys.stdout.write(f"\n  [tool] {name}...\n")
                sys.stdout.flush()

        if kwargs.get("complete"):
            self._active_tool = None


class Terminal:
    """Rich terminal UI with full plain-text fallback."""

    def __init__(self) -> None:
        self._console = Console() if _RICH else None

    def welcome(self, version: str = "1.0") -> None:
        if _RICH and self._console:
            body = Text.assemble(
                ("NOVA", "bold cyan"),
                " - ",
                ("Nova-powered Operations Value Advisor", "italic"),
                "\n\n",
                ("Model:  ", "dim"),
                ("Amazon Bedrock Nova Pro", "bold green"),
                "\nTools:  8 live AWS tools (FinOps · Operations · Security)\n\n",
                ("Ask about costs, anomalies, budgets, idle instances, or security posture.\n", ""),
                ("Type ", "dim"),
                ("/help", "bold yellow"),
                (" for commands  ·  ", "dim"),
                ("/quit", "bold yellow"),
                (" to exit", "dim"),
            )
            self._console.print(
                Panel(body, title=f"[bold cyan]NOVA v{version}[/bold cyan]", border_style="cyan", padding=(1, 2))
            )
        else:
            print(f"\nNOVA v{version} - Nova-powered Operations Value Advisor")
            print("Model: Amazon Bedrock Nova Pro | 8 live AWS tools")
            print("Type /help for commands or /quit to exit.\n")

    def commands(self) -> None:
        if _RICH and self._console:
            t = Table(title="Commands", show_header=True, header_style="bold cyan")
            t.add_column("Command", style="bold yellow", width=16)
            t.add_column("Description")
            t.add_row("/report", "Generate a full FinOps session summary")
            t.add_row("/costs [N]", "Cost summary for the past N days (default 30)")
            t.add_row("/history", "Show last 3 conversation turns")
            t.add_row("/reset", "Clear conversation and start fresh")
            t.add_row("/help", "Show this menu")
            t.add_row("/quit", "Exit with session metrics")
            self._console.print(t)
        else:
            print("Commands: /report  /costs [N]  /history  /reset  /help  /quit")

    def rule(self, title: str = "") -> None:
        if _RICH and self._console:
            self._console.rule(f"[dim]{title}[/dim]" if title else "")
        else:
            print(f"\n{'-' * 60}{('  ' + title) if title else ''}")

    def info(self, msg: str) -> None:
        if _RICH and self._console:
            self._console.print(f"[dim cyan]{msg}[/dim cyan]")
        else:
            print(msg)

    def prompt(self) -> str:
        if _RICH and self._console:
            return self._console.input("[bold green]you>[/bold green] ")
        return input("you> ")

    def error(self, msg: str) -> None:
        if _RICH and self._console:
            self._console.print(
                Panel(f"[red]{msg}[/red]", title="[bold red]Error[/bold red]", border_style="red")
            )
        else:
            print(f"\n[ERROR] {msg}\n")

    def metrics(self, token_usage: dict, tool_log: str, elapsed_s: float) -> None:
        if _RICH and self._console:
            t = Table(show_header=False, box=None, padding=(0, 2))
            t.add_column("k", style="dim")
            t.add_column("v", style="bold")
            t.add_row("Input tokens", str(token_usage.get("inputTokens", "-")))
            t.add_row("Output tokens", str(token_usage.get("outputTokens", "-")))
            t.add_row("Total tokens", str(token_usage.get("totalTokens", "-")))
            t.add_row("Session duration", f"{elapsed_s:.0f}s")
            self._console.print(
                Panel(t, title="[bold cyan]NOVA - Session Complete[/bold cyan]", border_style="cyan")
            )
            if tool_log:
                self._console.print(f"[dim]{tool_log}[/dim]")
        else:
            print("\n-- Session Metrics --")
            for k, v in token_usage.items():
                print(f"  {k}: {v}")
            print(f"  duration: {elapsed_s:.0f}s")
            if tool_log:
                print(tool_log)
