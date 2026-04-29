"""A2A Orchestrator.

M5 mode (default): orchestrator-mediated chain A (Researcher) → B (Summarizer).
M7 mode (`--via-editor`): orchestrator makes ONE call to Editor, and Editor
itself acts as an A2A client internally to call Researcher and Summarizer —
proving the peer-to-peer claim.

Run from this directory (relevant agents must already be running):
    uv run orchestrator.py "octopuses"                # M5 chain
    uv run orchestrator.py "octopuses" --via-editor   # M7 via Editor
    uv run orchestrator.py                            # defaults topic
"""
import asyncio
import json
import sys
import uuid
from typing import Any

import httpx
from a2a.client import ClientConfig, create_client
from a2a.types.a2a_pb2 import Message, Part, Role, SendMessageRequest, TaskState

CLIENT_TIMEOUT_SECONDS = 180.0

RESEARCHER_BASE_URL = "http://localhost:8001"
SUMMARIZER_BASE_URL = "http://localhost:8002"
EDITOR_BASE_URL = "http://localhost:8003"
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
    """Send `text` to the agent at `base_url`, return concatenated text.

    Handles both streaming (M6 — Researcher emits artifact_update chunks with
    append=True) and non-streaming agents transparently. Streamed deltas are
    printed inline so you can watch tokens arrive.

    We supply a long-timeout httpx client via ClientConfig because the Editor's
    full cascade (Researcher + Summarizer + its own Claude call) can take longer
    than the default httpx timeout.
    """
    http = httpx.AsyncClient(timeout=CLIENT_TIMEOUT_SECONDS)
    client = await create_client(base_url, client_config=ClientConfig(httpx_client=http))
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
        in_stream = False
        async for event in client.send_message(request):
            kind = event.WhichOneof("payload")
            if kind == "artifact_update":
                if not in_stream:
                    print(f"← [{label}] event: artifact_update (streaming)")
                    print(f"  [{label}] ", end="", flush=True)
                    in_stream = True
                for part in event.artifact_update.artifact.parts:
                    if part.text:
                        collected.append(part.text)
                        print(part.text, end="", flush=True)
                if event.artifact_update.last_chunk:
                    print()
                    in_stream = False
                continue

            if in_stream:
                print()
                in_stream = False

            print(f"← [{label}] event: {kind}")
            if kind == "message":
                for part in event.message.parts:
                    if part.text:
                        collected.append(part.text)
            elif kind == "status_update":
                state_name = TaskState.Name(event.status_update.status.state)
                print(f"  [{label}] status -> {state_name}")
            elif kind == "task":
                state_name = TaskState.Name(event.task.status.state)
                print(f"  [{label}] task id={event.task.id} state={state_name}")
        return "".join(collected).strip()
    finally:
        await client.close()
        await http.aclose()


async def run_chain(topic: str) -> None:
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


async def run_via_editor(topic: str) -> None:
    print("=" * 60)
    print("Step 1 — Discover Agent C (Editor) via its Agent Card")
    print("=" * 60)
    editor_card = await fetch_card(EDITOR_BASE_URL)
    print(f"  C @ {EDITOR_BASE_URL}: {summarize_card(editor_card)}")
    print()

    print("=" * 60)
    print(f"Step 2 — Ask Editor to compose a brief on {topic!r}")
    print("  (Editor will internally call Researcher + Summarizer as an A2A client.)")
    print("=" * 60)
    brief = await call_agent(EDITOR_BASE_URL, topic, label="C")
    print()
    print("Editor returned:")
    print(brief)
    print()

    print("=" * 60)
    print("Agent-to-agent cascade complete (one orchestrator call, three agents involved)")
    print("=" * 60)
    print(json.dumps({"topic": topic, "brief": brief}, indent=2))


def parse_args(argv: list[str]) -> tuple[str, bool]:
    args = [a for a in argv[1:] if a]
    via_editor = "--via-editor" in args
    positional = [a for a in args if not a.startswith("--")]
    topic = positional[0] if positional else "the Agent2Agent protocol"
    return topic, via_editor


if __name__ == "__main__":
    topic, via_editor = parse_args(sys.argv)
    if via_editor:
        asyncio.run(run_via_editor(topic))
    else:
        asyncio.run(run_chain(topic))
