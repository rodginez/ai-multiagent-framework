"""
Scryfall API tools — used by card_rules and commander_rules agents.
https://scryfall.com/docs/api
"""

import httpx

BASE_URL = "https://api.scryfall.com"


def _get(path: str, params: dict | None = None) -> dict:
    with httpx.Client(timeout=10) as client:
        resp = client.get(f"{BASE_URL}{path}", params=params)
        resp.raise_for_status()
        return resp.json()


# ── Tool implementations ──────────────────────────────────────────────────────

def search_card(card_name: str) -> dict:
    """
    Search for a card by name using Scryfall fuzzy search.
    Returns card data including oracle text, type line, legalities, etc.
    """
    try:
        data = _get("/cards/named", params={"fuzzy": card_name})
        return {
            "name": data.get("name"),
            "mana_cost": data.get("mana_cost"),
            "type_line": data.get("type_line"),
            "oracle_text": data.get("oracle_text"),
            "colors": data.get("colors", []),
            "color_identity": data.get("color_identity", []),
            "keywords": data.get("keywords", []),
            "legalities": data.get("legalities", {}),
            "power": data.get("power"),
            "toughness": data.get("toughness"),
            "loyalty": data.get("loyalty"),
            "scryfall_uri": data.get("scryfall_uri"),
        }
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return {"error": f"Card '{card_name}' not found on Scryfall."}
        return {"error": f"Scryfall API error: {e.response.status_code}"}


def get_card_rulings(card_name: str) -> dict:
    """
    Fetch official rulings for a card from Scryfall.
    Rulings are clarifications issued by Wizards of the Coast.
    """
    try:
        # First get the card to find its Oracle ID
        card = _get("/cards/named", params={"fuzzy": card_name})
        oracle_id = card.get("oracle_id")
        if not oracle_id:
            return {"error": "Could not retrieve oracle_id for card."}

        rulings_data = _get(f"/cards/{card['id']}/rulings")
        rulings = rulings_data.get("data", [])

        return {
            "card_name": card.get("name"),
            "rulings": [
                {"date": r["published_at"], "text": r["comment"]}
                for r in rulings
            ],
            "total": len(rulings),
        }
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return {"error": f"Card '{card_name}' not found."}
        return {"error": f"Scryfall API error: {e.response.status_code}"}


def search_cards_by_query(query: str, limit: int = 10) -> dict:
    """
    Advanced Scryfall search using full query syntax.
    Useful for finding cards that match specific criteria.
    Examples: 'type:legendary color:blue', 'o:\"draw a card\" cmc<=3'
    """
    try:
        data = _get("/cards/search", params={"q": query, "page": 1})
        cards = data.get("data", [])[:limit]
        return {
            "total_found": data.get("total_cards", 0),
            "cards": [
                {
                    "name": c.get("name"),
                    "type_line": c.get("type_line"),
                    "mana_cost": c.get("mana_cost"),
                    "oracle_text": c.get("oracle_text"),
                }
                for c in cards
            ],
        }
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return {"error": "No cards found matching that query."}
        return {"error": f"Scryfall API error: {e.response.status_code}"}


def check_commander_legality(card_name: str) -> dict:
    """
    Check whether a card is legal, banned, or restricted in Commander format.
    """
    result = search_card(card_name)
    if "error" in result:
        return result

    commander_status = result["legalities"].get("commander", "unknown")
    return {
        "card_name": result["name"],
        "commander_legality": commander_status,
        "color_identity": result["color_identity"],
        "type_line": result["type_line"],
    }


# ── Anthropic tool definitions (passed to Claude) ─────────────────────────────

SCRYFALL_TOOL_DEFINITIONS = [
    {
        "name": "search_card",
        "description": (
            "Search for a Magic: The Gathering card by name on Scryfall. "
            "Returns oracle text, type line, mana cost, color identity, keywords, and legalities. "
            "Use this when you need to look up what a card does."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "card_name": {
                    "type": "string",
                    "description": "The name of the card to search for. Fuzzy matching is supported.",
                }
            },
            "required": ["card_name"],
        },
    },
    {
        "name": "get_card_rulings",
        "description": (
            "Fetch official rulings (clarifications) for a card published by Wizards of the Coast. "
            "Use this when a player asks about edge cases, interactions, or how a specific card works "
            "in non-obvious situations."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "card_name": {
                    "type": "string",
                    "description": "The name of the card to get rulings for.",
                }
            },
            "required": ["card_name"],
        },
    },
    {
        "name": "search_cards_by_query",
        "description": (
            "Search for cards using Scryfall's advanced query syntax. "
            "Useful for finding cards that share a property (e.g. all legendary blue creatures, "
            "all cards with 'exile' in their oracle text). "
            "Uses Scryfall search syntax: https://scryfall.com/docs/syntax"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Scryfall search query. Examples: 'type:legendary color:blue', 'o:\"draw a card\" cmc<=3'",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of results to return (default: 10).",
                    "default": 10,
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "check_commander_legality",
        "description": (
            "Check whether a specific card is legal or banned in Commander format. "
            "Also returns the card's color identity, which determines which commanders can use it."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "card_name": {
                    "type": "string",
                    "description": "The name of the card to check.",
                }
            },
            "required": ["card_name"],
        },
    },
]

# Dispatch map: tool name → function
SCRYFALL_TOOL_MAP = {
    "search_card": search_card,
    "get_card_rulings": get_card_rulings,
    "search_cards_by_query": search_cards_by_query,
    "check_commander_legality": check_commander_legality,
}
