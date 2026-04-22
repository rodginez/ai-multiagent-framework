"""
MTG Multi-Agent System — CLI entry point.

Usage:
  # Interactive mode (REPL)
  python main.py

  # Single question mode
  python main.py "Is Thassa's Oracle banned in Commander?"

  # Verbose mode (shows routing decisions)
  python main.py --verbose "What combos does Isochron Scepter have?"
"""

import os
import sys
import argparse
from pathlib import Path

from dotenv import load_dotenv
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Prompt
from rich.rule import Rule
from rich.text import Text

import anthropic
from mtg_agents.supervisor import SupervisorAgent

load_dotenv(dotenv_path=Path(__file__).parent / ".env", override=True)

console = Console()

BANNER = """
╔══════════════════════════════════════════════════════╗
║        🧙 MTG Multi-Agent Rules System 🧙            ║
║                                                      ║
║  Specialists:  Commander Rules · Magic Rules         ║
║                Card Rules · Combos & Interactions    ║
╚══════════════════════════════════════════════════════╝
"""

EXAMPLE_QUESTIONS = [
    "Is Thassa's Oracle banned in Commander?",
    "How does the stack work when two players want to respond?",
    "What does Rhystic Study do and when does it trigger?",
    "What combos does Isochron Scepter have?",
    "Can I put a green card in a Niv-Mizzet Reborn Commander deck?",
    "Does Deathtouch work with trample? How is damage assigned?",
]


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="MTG Multi-Agent Rules System",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="\n".join(f"  {q}" for q in EXAMPLE_QUESTIONS),
    )
    parser.add_argument(
        "question",
        nargs="?",
        help="Ask a single question (omit for interactive mode)",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Show routing decisions and agent calls",
    )
    return parser


def ask(supervisor: SupervisorAgent, question: str, verbose: bool = False) -> None:
    console.print()
    console.print(Panel(Text(question, style="bold cyan"), title="Question", border_style="cyan"))

    with console.status("[bold yellow]Routing to specialist agents...[/bold yellow]"):
        answer = supervisor.run(question, verbose=verbose)

    console.print()
    console.print(Rule("[bold green]Answer[/bold green]", style="green"))
    console.print(Markdown(answer))
    console.print()


def interactive_loop(supervisor: SupervisorAgent, verbose: bool = False) -> None:
    console.print(BANNER, style="bold magenta")
    console.print("Type [bold cyan]exit[/bold cyan] or [bold cyan]quit[/bold cyan] to leave.\n")
    console.print("[dim]Example questions:[/dim]")
    for q in EXAMPLE_QUESTIONS:
        console.print(f"  [dim]• {q}[/dim]")
    console.print()

    while True:
        try:
            question = Prompt.ask("[bold yellow]Your question[/bold yellow]").strip()
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]Goodbye![/dim]")
            break

        if not question:
            continue

        if question.lower() in {"exit", "quit", "q"}:
            console.print("[dim]Goodbye![/dim]")
            break

        ask(supervisor, question, verbose=verbose)


def main() -> None:
    parser = build_arg_parser()
    args = parser.parse_args()

    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        console.print("[bold red]Error:[/bold red] ANTHROPIC_API_KEY not set. Copy .env.example → .env and add your key.")
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)
    supervisor = SupervisorAgent(client)

    if args.question:
        # Single-shot mode
        ask(supervisor, args.question, verbose=args.verbose)
    else:
        # Interactive REPL
        interactive_loop(supervisor, verbose=args.verbose)


if __name__ == "__main__":
    main()
