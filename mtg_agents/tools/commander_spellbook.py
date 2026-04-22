"""
Commander Spellbook API tools — used by the combos agent.
https://commanderspellbook.com  |  https://backend.commanderspellbook.com/
"""

import httpx

BASE_URL = "https://backend.commanderspellbook.com"


def _get(path: str, params: dict | None = None) -> dict:
    with httpx.Client(timeout=15, follow_redirects=True) as client:
        resp = client.get(f"{BASE_URL}{path}", params=params)
        resp.raise_for_status()
        return resp.json()


def _format_combo(combo: dict) -> dict:
    """Normalize a Commander Spellbook variant entry into a clean dict."""
    card_names = [u["card"]["name"] for u in combo.get("uses", []) if "card" in u]
    feature_names = [p["feature"]["name"] for p in combo.get("produces", []) if "feature" in p]
    requirement_names = [r["template"]["name"] for r in combo.get("requires", []) if "template" in r]

    return {
        "id": combo.get("id"),
        "cards": card_names,
        "produces": feature_names,
        "requires_templates": requirement_names,   # wildcard requirements (e.g. "any 1-mana permanent")
        "description": combo.get("description", ""),
        "easy_prerequisites": combo.get("easyPrerequisites", ""),
        "notable_prerequisites": combo.get("notablePrerequisites", ""),
        "mana_needed": combo.get("manaNeeded", ""),
        "popularity": combo.get("popularity", 0),
        "spellbook_url": f"https://commanderspellbook.com/combo/{combo.get('id', '')}",
    }


# ── Tool implementations ──────────────────────────────────────────────────────

def find_combos_for_card(card_name: str, limit: int = 5) -> dict:
    """
    Find all known combos that include a specific card.
    Returns combo descriptions, required cards, and what the combo produces.
    """
    try:
        # 'q' is the free-text search parameter — it matches against card names in variants
        data = _get("/variants/", params={"q": card_name, "limit": limit})
        results = data.get("results", [])
        if not results:
            return {"card": card_name, "combos": [], "message": "No combos found for this card."}

        return {
            "card": card_name,
            "total_found": data.get("count") or len(results),
            "combos": [_format_combo(c) for c in results[:limit]],
        }
    except httpx.HTTPStatusError as e:
        return {"error": f"Commander Spellbook API error: {e.response.status_code}"}


def find_combos_for_cards(card_names: list[str], limit: int = 5) -> dict:
    """
    Find combos that use ALL of the specified cards together.
    Useful when a player already has a set of cards and wants to know if they combo.
    """
    try:
        # Search for all card names joined — the 'q' param searches across all cards in a variant
        query = " ".join(card_names)
        data = _get("/variants/", params={"q": query, "limit": limit})

        results = data.get("results", [])
        if not results:
            return {
                "cards": card_names,
                "combos": [],
                "message": "No combos found using all these cards together.",
            }

        # Post-filter: keep only combos that actually contain ALL requested cards
        def has_all_cards(combo: dict) -> bool:
            combo_card_names = {u["card"]["name"].lower() for u in combo.get("uses", []) if "card" in u}
            return all(cn.lower() in combo_card_names for cn in card_names)

        filtered = [c for c in results if has_all_cards(c)]
        if not filtered:
            filtered = results  # fall back to unfiltered if strict match yields nothing

        return {
            "cards": card_names,
            "total_found": len(filtered),
            "combos": [_format_combo(c) for c in filtered[:limit]],
        }
    except httpx.HTTPStatusError as e:
        return {"error": f"Commander Spellbook API error: {e.response.status_code}"}


def find_combos_by_result(result_description: str, limit: int = 5) -> dict:
    """
    Find combos that produce a specific result or effect.
    Examples: 'infinite mana', 'infinite tokens', 'draw your library'.
    """
    try:
        # Try 'produces' param first; fall back to 'q' if no results
        data = _get("/variants/", params={"produces": result_description, "limit": limit})
        results = data.get("results", [])

        if not results:
            # Fallback: free-text search
            data = _get("/variants/", params={"q": result_description, "limit": limit})
            results = data.get("results", [])

        if not results:
            return {
                "result": result_description,
                "combos": [],
                "message": f"No combos found that produce '{result_description}'.",
            }

        return {
            "result": result_description,
            "total_found": data.get("count") or len(results),
            "combos": [_format_combo(c) for c in results[:limit]],
        }
    except httpx.HTTPStatusError as e:
        return {"error": f"Commander Spellbook API error: {e.response.status_code}"}


# ── Anthropic tool definitions ─────────────────────────────────────────────────

SPELLBOOK_TOOL_DEFINITIONS = [
    {
        "name": "find_combos_for_card",
        "description": (
            "Find all known Commander combos that include a specific card. "
            "Returns the combo pieces, what each combo produces (e.g. infinite mana, win the game), "
            "prerequisites, and step-by-step instructions."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "card_name": {
                    "type": "string",
                    "description": "The name of the card to search combos for.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of combos to return (default: 5).",
                    "default": 5,
                },
            },
            "required": ["card_name"],
        },
    },
    {
        "name": "find_combos_for_cards",
        "description": (
            "Find combos that use ALL of the specified cards together. "
            "Use this when a player asks 'do these cards combo?' or "
            "'what can I do with X, Y, and Z together?'"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "card_names": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of card names that must all appear in the combo.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of combos to return (default: 5).",
                    "default": 5,
                },
            },
            "required": ["card_names"],
        },
    },
    {
        "name": "find_combos_by_result",
        "description": (
            "Find combos that produce a specific result or win condition. "
            "Use this when a player asks 'how do I go infinite with mana?' or "
            "'what combos let me draw my whole deck?'"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "result_description": {
                    "type": "string",
                    "description": "The desired combo result. Examples: 'infinite mana', 'infinite tokens', 'draw your library', 'win the game'.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of combos to return (default: 5).",
                    "default": 5,
                },
            },
            "required": ["result_description"],
        },
    },
]

SPELLBOOK_TOOL_MAP = {
    "find_combos_for_card": find_combos_for_card,
    "find_combos_for_cards": find_combos_for_cards,
    "find_combos_by_result": find_combos_by_result,
}
