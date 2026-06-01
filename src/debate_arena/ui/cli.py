"""Terminal CLI menu for the Debate Arena. Thin wrapper around DebateSDK.

Run with:  uv run python -m debate_arena.ui.cli
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table

from debate_arena.sdk.events import SDKEvent
from debate_arena.sdk.sdk import DebateSDK

console = Console()


def _show_config(sdk: DebateSDK) -> None:
    setup = sdk.setup()
    debate = sdk.debate_config()
    table = Table(title="Configuration", show_header=False)
    table.add_column("Key", style="bold cyan")
    table.add_column("Value")
    table.add_row("Topic", debate.topic)
    table.add_row("Pings per side", str(debate.pings_per_side))
    table.add_row("Word budget per ping", str(debate.ping_max_words))
    table.add_row("Pro provider", setup.agents["pro"].provider)
    table.add_row("Con provider", setup.agents["con"].provider)
    table.add_row("Judge provider", setup.agents["judge"].provider)
    console.print(table)


def _print_argument(data: dict[str, object]) -> None:
    role = str(data.get("from", "?")).upper()
    rnd = data.get("round", "?")
    color = "green" if role == "PRO" else "red" if role == "CON" else "yellow"
    console.print(
        Panel(
            Markdown(str(data.get("content", ""))),
            title=f"[{color}]{role} · round {rnd}[/{color}]",
            border_style=color,
        )
    )
    cites = data.get("citations") or []
    if cites:
        for i, c in enumerate(cites, 1):  # type: ignore[arg-type]
            console.print(f"  [{i}] {c.get('title', '')} — {c.get('url', '')}")


def _print_verdict(data: dict[str, object]) -> None:
    verdict = data.get("verdict", {})  # type: ignore[assignment]
    totals = data.get("weighted_totals", {})  # type: ignore[assignment]
    winner = str(verdict.get("winner", "?")).upper()  # type: ignore[union-attr]
    console.print(
        Panel(f"[bold green]Winner: {winner}[/bold green]", title="Verdict", border_style="green")
    )
    table = Table(title="Scores")
    table.add_column("Criterion")
    table.add_column("PRO", justify="right")
    table.add_column("CON", justify="right")
    pro_scores = verdict.get("scores", {}).get("pro", {})  # type: ignore[union-attr]
    con_scores = verdict.get("scores", {}).get("con", {})  # type: ignore[union-attr]
    for k in pro_scores:  # type: ignore[union-attr]
        table.add_row(k, f"{pro_scores[k]:.2f}", f"{con_scores.get(k, 0):.2f}")  # type: ignore[index]
    if totals:
        table.add_row(
            "[bold]weighted total[/bold]",
            f"{totals.get('pro', 0):.3f}",  # type: ignore[union-attr]
            f"{totals.get('con', 0):.3f}",  # type: ignore[union-attr]
        )
    console.print(table)
    console.print(
        Panel(
            Markdown(str(verdict.get("rationale", ""))),  # type: ignore[union-attr]
            title="Rationale",
        )
    )


async def _run_debate_streaming() -> None:
    sdk = DebateSDK()
    console.print("[bold]Spawning Pro & Con agents…[/bold]")
    transcript: list[dict] = []
    async for event in sdk.stream_debate():
        assert isinstance(event, SDKEvent)
        if event.kind == "argument":
            transcript.append(event.data)
            _print_argument(event.data)
        elif event.kind == "phase":
            console.print(f"[dim]Phase: {event.data.get('name')}[/dim]")
        elif event.kind == "verdict":
            _print_verdict(event.data)


def _list_transcripts() -> None:
    root = Path(__file__).resolve().parents[3]
    folder = root / "logs" / "transcripts"
    if not folder.is_dir():
        console.print("[yellow]No transcripts yet.[/yellow]")
        return
    files = sorted(folder.glob("debate-*.jsonl"))
    if not files:
        console.print("[yellow]No transcripts yet.[/yellow]")
        return
    table = Table(title="Saved transcripts")
    table.add_column("#", justify="right")
    table.add_column("File")
    table.add_column("Bytes", justify="right")
    for i, p in enumerate(files, 1):
        table.add_row(str(i), str(p.name), str(p.stat().st_size))
    console.print(table)


MENU = """
[bold cyan]AI Debate Arena[/bold cyan]
  1) Show configuration
  2) Run a debate
  3) List saved transcripts
  4) Quit
"""


def main() -> None:
    sdk = DebateSDK()
    console.print(f"[bold]Debate Arena v{sdk.version}[/bold]")
    while True:
        console.print(MENU)
        try:
            choice = input("Select> ").strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\nGoodbye.")
            return
        if choice == "1":
            _show_config(sdk)
        elif choice == "2":
            try:
                asyncio.run(_run_debate_streaming())
            except KeyboardInterrupt:
                console.print("[yellow]Interrupted.[/yellow]")
            except Exception as exc:
                console.print(f"[red]Debate failed:[/red] {exc}")
        elif choice == "3":
            _list_transcripts()
        elif choice == "4":
            return
        else:
            console.print("[yellow]Unknown choice.[/yellow]")


if __name__ == "__main__":
    sys.exit(main())
