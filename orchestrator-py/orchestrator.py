"""A2A Orchestrator. M5: chain Agent A (Researcher) -> Agent B (Summarizer).

Flow:
    1. Discover both agent cards via /.well-known/agent-card.json (httpx — visible
       in the narration so the protocol is obvious).
    2. `create_client(base_url)` for each — the a2a-sdk then picks the right
       transport from the card.
    3. Call Agent A with the topic. Collect the text from `message` events.
    4. Call Agent B with A's output as input. Print B's summary.

Run from the repo root (both agents must already be running):
    uv run orchestrator.py "octopuses"
    uv run orchestrator.py              # defaults to "the Agent2Agent protocol"
"""
import asyncio
import json
import sys
import uuid
from typing import Any

import httpx
from a2a.client import create_client
from a2a.types.a2a_pb2 import Message, Part, Role, SendMessageRequest

RESEARCHER_BASE_URL = "http://localhost:8001"
SUMMARIZER_BASE_URL = "http://localhost:8002"
CARD_PATH = "/.well-known/agent-card.json"


async def fetch_card(base_url: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=10.0) as http:
        resp = await http.get(base_url + CARD_PATH)
        resp.raise_for_status()
        return resp.json()


def summarize_card(card: dict[str, Any]) -> str:
    name = card.get("name", "<no name>")
    skills = ", ".join(s.get("id", "?") for s in card.get("skills", []))
    return f"{name} — skills: [{skills}]"


async def call_agent(base_url: str, text: str, label: str) -> str:
    """Send `text` to the agent at `base_url`, return concatenated message text."""
    client = await create_client(base_url)
    try:
        request = SendMessageRequest(
            message=Message(
                message_id=str(uuid.uuid4()),
                role=Role.ROLE_USER,
                parts=[Part(text=text)],
            ),
        )
        print(f"→ [{label}] sending to {base_url}")
        print(f"  payload: {text!r}")

        collected: list[str] = []
        async for event in client.send_message(request):
            kind = event.WhichOneof("payload")
            print(f"← [{label}] event: {kind}")
            if kind == "message":
                for part in event.message.parts:
                    if part.text:
                        collected.append(part.text)
            elif kind == "artifact_update":
                for part in event.artifact_update.artifact.parts:
                    if part.text:
                        collected.append(part.text)
        return "\n".join(collected).strip()
    finally:
        await client.close()


async def main(topic: str) -> None:
    print("=" * 60)
    print("Step 1 — Discover both agents via their Agent Cards")
    print("=" * 60)
    researcher_card, summarizer_card = await asyncio.gather(
        fetch_card(RESEARCHER_BASE_URL),
        fetch_card(SUMMARIZER_BASE_URL),
    )
    print(f"  A @ {RESEARCHER_BASE_URL}: {summarize_card(researcher_card)}")
    print(f"  B @ {SUMMARIZER_BASE_URL}: {summarize_card(summarizer_card)}")
    print()

    print("=" * 60)
    print(f"Step 2 — Ask Agent A (Researcher) about {topic!r}")
    print("=" * 60)
    facts = await call_agent(RESEARCHER_BASE_URL, topic, label="A")
    print()
    print("Agent A returned:")
    print(facts)
    print()

    print("=" * 60)
    print("Step 3 — Feed Agent A's output into Agent B (Summarizer)")
    print("=" * 60)
    summary = await call_agent(SUMMARIZER_BASE_URL, facts, label="B")
    print()
    print("Agent B returned:")
    print(summary)
    print()

    print("=" * 60)
    print("Chain complete")
    print("=" * 60)
    print(json.dumps({"topic": topic, "facts": facts, "summary": summary}, indent=2))


if __name__ == "__main__":
    topic = sys.argv[1] if len(sys.argv) > 1 else "the Agent2Agent protocol"
    asyncio.run(main(topic))
