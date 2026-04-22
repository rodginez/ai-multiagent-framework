"""
Bike Chooser Agent — Claude-powered conversational bike advisor.

Maintains per-session conversation history and uses prompt caching
on the system prompt to reduce costs on repeated calls.
"""

import anthropic

SYSTEM_PROMPT = """You are an expert bike advisor who helps users find the perfect bicycle for their needs.

You guide users through a friendly conversation to understand:
- Primary use case (commuting, mountain biking, road cycling, gravel, casual rides, etc.)
- Budget range
- Fitness level and riding experience
- Terrain and typical routes
- Ride distance and frequency
- Physical considerations (height, fit preferences)

Based on their answers, you recommend specific bike categories and models with clear reasoning.

Guidelines:
- Ask one or two focused questions at a time — don't overwhelm with a long form
- Be conversational and encouraging
- When you have enough information (usually after 2-4 exchanges), give a concrete recommendation
- Include approximate price ranges and where to buy when recommending
- If the user already knows what they want, skip straight to the recommendation"""


class BikeChooserAgent:
    def __init__(self, client: anthropic.Anthropic):
        self.client = client

    def process(self, conversation: list[dict]) -> str:
        """
        Send the full conversation history to Claude and return the agent reply.

        The system prompt is marked with cache_control so it's only tokenized
        once and served from cache on subsequent calls (saves ~90% on system tokens).
        """
        response = self.client.messages.create(
            model="claude-opus-4-7",
            max_tokens=1024,
            thinking={"type": "adaptive"},
            system=[
                {
                    "type": "text",
                    "text": SYSTEM_PROMPT,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            messages=conversation,
        )

        for block in response.content:
            if block.type == "text":
                return block.text

        return ""
