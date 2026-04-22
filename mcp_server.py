"""
MTG Multi-Agent MCP Server

Exposes the supervisor as MCP tools that Claude (or any MCP client) can call.
Runs as a stdio server — Claude Code spawns it as a subprocess.

Tools exposed:
  ask_mtg        — general MTG question, routed to the right specialist
  ask_rules      — force-route to magic_rules_agent
  ask_commander  — force-route to commander_rules_agent
  ask_card       — force-route to card_rules_agent
  ask_combos     — force-route to combos_agent

Usage (in Claude Code settings.json):
  {
    "mcpServers": {
      "mtg-agents": {
        "command": "/path/to/.venv/bin/python",
        "args": ["/path/to/mcp_server.py"]
      }
    }
  }
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
import anthropic

# ── Bootstrap ─────────────────────────────────────────────────────────────────

# Load .env from the same directory as this file
load_dotenv(dotenv_path=Path(__file__).parent / ".env", override=True)

api_key = os.getenv("ANTHROPIC_API_KEY")
if not api_key:
    raise RuntimeError(
        "ANTHROPIC_API_KEY not set. Add it to .env in the project root."
    )

# Change working directory so relative config paths (config/agents/, etc.) resolve
os.chdir(Path(__file__).parent)

client = anthropic.Anthropic(api_key=api_key)

# Lazy-load the supervisor on first tool call (keeps startup fast)
_supervisor = None

def _get_supervisor():
    global _supervisor
    if _supervisor is None:
        from mtg_agents.supervisor import SupervisorAgent
        _supervisor = SupervisorAgent(client)
    return _supervisor

# ── MCP Server ────────────────────────────────────────────────────────────────

mcp = FastMCP(
    name="mtg-agents",
    instructions=(
        "Magic: The Gathering multi-agent rules system. "
        "Routes questions to specialist agents for Commander rules, "
        "general MTG rules, card-specific rules, and combo/interaction lookups. "
        "Use ask_mtg for any question — it auto-routes. "
        "Use the specific tools when you know the domain."
    ),
)


@mcp.tool()
def ask_mtg(question: str) -> str:
    """
    Ask any Magic: The Gathering question.

    The supervisor automatically routes to the right specialist:
    - Commander/EDH format rules → commander_rules_agent
    - General game mechanics (stack, priority, combat) → magic_rules_agent
    - Specific card text, rulings, errata → card_rules_agent
    - Combos, interactions, infinite loops → combos_agent

    Examples:
    - "Is Thassa's Oracle banned in Commander?"
    - "How does deathtouch interact with trample?"
    - "What does Rhystic Study do?"
    - "What combos does Isochron Scepter have?"
    """
    return _get_supervisor().run(question)


@mcp.tool()
def ask_rules(question: str) -> str:
    """
    Ask about general Magic: The Gathering Comprehensive Rules.

    Use for: the stack and priority, turn structure, keyword mechanics
    (flying, trample, deathtouch…), triggered vs. activated vs. static abilities,
    the layer system, replacement effects, state-based actions, combat rules.

    Examples:
    - "How does the stack resolve when two players respond?"
    - "What is the difference between a triggered and activated ability?"
    - "How does deathtouch work with trample?"
    """
    agent = _get_supervisor()._agents.get("magic_rules_agent")
    if agent is None:
        return "magic_rules_agent not found. Check config/agents/magic_rules.yaml."
    return agent.run(question)


@mcp.tool()
def ask_commander(question: str) -> str:
    """
    Ask about Commander (EDH) format rules.

    Use for: color identity, commander tax, the command zone, the official banlist,
    partner commanders, commander damage (21 combat = elimination), 40 life total,
    multiplayer mechanics (monarch, initiative, goad), Brawl, Oathbreaker.

    Examples:
    - "Can I put a green card in a Niv-Mizzet Reborn deck?"
    - "How does commander tax work?"
    - "What is the current Commander banlist?"
    """
    agent = _get_supervisor()._agents.get("commander_rules_agent")
    if agent is None:
        return "commander_rules_agent not found. Check config/agents/commander_rules.yaml."
    return agent.run(question)


@mcp.tool()
def ask_card(card_name: str, question: str) -> str:
    """
    Ask about a specific Magic: The Gathering card.

    Fetches the card's oracle text from Scryfall and includes official WotC rulings.
    Use for: how a card works, what its text means, official rulings, errata,
    timing of its abilities, common misunderstandings.

    Args:
        card_name: The exact (or approximate) name of the card.
        question: Your specific question about the card.

    Examples:
        card_name="Rhystic Study", question="When exactly does the trigger go on the stack?"
        card_name="Teferi, Time Raveler", question="Does this prevent opponents from responding?"
    """
    agent = _get_supervisor()._agents.get("card_rules_agent")
    if agent is None:
        return "card_rules_agent not found. Check config/agents/card_rules.yaml."
    full_question = f"Card: {card_name}\nQuestion: {question}"
    return agent.run(full_question)


@mcp.tool()
def ask_combos(question: str) -> str:
    """
    Find and explain Magic: The Gathering combos and card interactions.

    Searches Commander Spellbook for known combo lines.
    Use for: what combos a card has, whether cards go infinite together,
    step-by-step combo walkthroughs, what a combo produces.

    Examples:
    - "What combos does Isochron Scepter have?"
    - "Do Dramatic Reversal and Isochron Scepter combo?"
    - "What are the best infinite mana combos in Commander?"
    - "How does the Thassa's Oracle + Demonic Consultation combo work?"
    """
    agent = _get_supervisor()._agents.get("combos_agent")
    if agent is None:
        return "combos_agent not found. Check config/agents/combos.yaml."
    return agent.run(question)


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
        help="stdio for Claude Code / local use; streamable-http for Claude.ai / remote use",
    )
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind (HTTP mode)")
    parser.add_argument("--port", type=int, default=8000, help="Port to listen on (HTTP mode)")
    args = parser.parse_args()

    if args.transport == "streamable-http":
        mcp.run(transport="streamable-http", host=args.host, port=args.port)
    else:
        mcp.run(transport="stdio")
