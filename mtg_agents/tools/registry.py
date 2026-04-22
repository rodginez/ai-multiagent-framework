"""
Tool Registry — central map of tool_name → (function, anthropic_schema).

Agents declare which tools they want by name in their YAML config.
The registry resolves those names at load time.

To add a new tool:
  1. Implement the function in the appropriate tools/*.py file
  2. Add its Anthropic schema alongside it (as done in scryfall.py / commander_spellbook.py)
  3. Register it here with register()

Nothing else needs to change — any agent YAML can immediately reference the new tool name.
"""

from typing import Callable

# Each entry: tool_name → {"fn": callable, "schema": dict}
_REGISTRY: dict[str, dict] = {}


def register(fn: Callable, schema: dict) -> None:
    """Register a tool function alongside its Anthropic tool schema."""
    name = schema["name"]
    _REGISTRY[name] = {"fn": fn, "schema": schema}


def get_tool(name: str) -> dict:
    """Return {"fn": ..., "schema": ...} for a registered tool name."""
    if name not in _REGISTRY:
        raise KeyError(
            f"Tool '{name}' is not registered. "
            f"Available tools: {sorted(_REGISTRY.keys())}"
        )
    return _REGISTRY[name]


def list_tools() -> list[str]:
    """Return sorted list of all registered tool names."""
    return sorted(_REGISTRY.keys())


def build_tool_definitions(tool_names: list[str]) -> list[dict]:
    """Return a list of Anthropic tool schemas for the given names."""
    return [get_tool(name)["schema"] for name in tool_names]


def build_tool_map(tool_names: list[str]) -> dict[str, Callable]:
    """Return a name→function dict for the given tool names."""
    return {name: get_tool(name)["fn"] for name in tool_names}


# ── Auto-register all known tools on import ───────────────────────────────────

from mtg_agents.tools.scryfall import (
    search_card,
    get_card_rulings,
    search_cards_by_query,
    check_commander_legality,
    SCRYFALL_TOOL_DEFINITIONS,
)
from mtg_agents.tools.commander_spellbook import (
    find_combos_for_card,
    find_combos_for_cards,
    find_combos_by_result,
    SPELLBOOK_TOOL_DEFINITIONS,
)

# Scryfall tools
_scryfall_fn_map = {
    "search_card": search_card,
    "get_card_rulings": get_card_rulings,
    "search_cards_by_query": search_cards_by_query,
    "check_commander_legality": check_commander_legality,
}
for schema in SCRYFALL_TOOL_DEFINITIONS:
    register(_scryfall_fn_map[schema["name"]], schema)

# Commander Spellbook tools
_spellbook_fn_map = {
    "find_combos_for_card": find_combos_for_card,
    "find_combos_for_cards": find_combos_for_cards,
    "find_combos_by_result": find_combos_by_result,
}
for schema in SPELLBOOK_TOOL_DEFINITIONS:
    register(_spellbook_fn_map[schema["name"]], schema)
