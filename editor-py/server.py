"""Agent C — Editor. M7: agent-to-agent.

Serves an A2A agent card at /.well-known/agent-card.json and a `compose` skill.

The interesting bit (the whole M7 point): inside the executor, Editor acts as an
A2A *client* — it discovers Researcher and Summarizer by their cards and calls
them directly, without an orchestrator in the middle. A single A2A call to
Editor cascades into two further A2A calls, proving the peer-to-peer claim.

Flow inside `compose`:
    1. Call Researcher (8001) → 3 bullet facts about the topic
    2. Call Summarizer (8002) → one-sentence summary of those facts
    3. Call Claude directly → synthesize a final editorial brief

Run (both Researcher and Summarizer must already be running):
    uv run server.py
"""
import os
import sys
import uuid
from pathlib import Path

import httpx
import uvicorn
from anthropic import AsyncAnthropicBedrock
from dotenv import load_dotenv
from starlette.applications import Starlette

from a2a.client import ClientConfig, create_client
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore
from a2a.types.a2a_pb2 import (
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    AgentSkill,
    Message,
    Part,
    Role,
    SendMessageRequest,
)

repo_root = Path(__file__).resolve().parents[1]
load_dotenv(repo_root / ".env")

HOST = "127.0.0.1"
PORT = 8003
RPC_PATH = "/a2a/jsonrpc"
RPC_URL = f"http://{HOST}:{PORT}{RPC_PATH}"

RESEARCHER_BASE_URL = "http://localhost:8001"
SUMMARIZER_BASE_URL = "http://localhost:8002"
PEER_TIMEOUT_SECONDS = 60.0

AWS_REGION = os.environ["AWS_REGION"]
BEDROCK_MODEL_ID = os.environ["BEDROCK_MODEL_ID"]

COMPOSE_SYSTEM_PROMPT = (
    "You are an editor. You will be given a topic, three bullet-point facts, "
    "and a one-sentence summary. Produce a short editorial brief with exactly "
    "three lines, in this order:\n"
    "HEADLINE: <punchy 6-10 word headline>\n"
    "SUMMARY: <the provided summary, lightly polished>\n"
    "TAKEAWAY: <one sentence — the single most interesting implication>\n"
    "No preamble, no markdown, no extra lines."
)


async def call_peer_agent(base_url: str, text: str, label: str) -> str:
    """Send `text` to the agent at `base_url`, return joined text from message/artifact events.

    This is the M7 bit — we're inside an executor, acting as an A2A client.
    """
    http = httpx.AsyncClient(timeout=PEER_TIMEOUT_SECONDS)
    client = await create_client(base_url, client_config=ClientConfig(httpx_client=http))
    try:
        request = SendMessageRequest(
            message=Message(
                message_id=str(uuid.uuid4()),
                role=Role.ROLE_USER,
                parts=[Part(text=text)],
            ),
        )
        print(f"  [Editor→{label}] → {base_url}", file=sys.stderr)
        # Streaming peers (e.g. Researcher post-M6) emit many small artifact_update
        # deltas; concatenate raw so we don't insert spurious whitespace between
        # tokens. Non-streaming peers emit a single text Part — same code path.
        collected: list[str] = []
        async for event in client.send_message(request):
            kind = event.WhichOneof("payload")
            if kind == "message":
                for part in event.message.parts:
                    if part.text:
                        collected.append(part.text)
            elif kind == "artifact_update":
                for part in event.artifact_update.artifact.parts:
                    if part.text:
                        collected.append(part.text)
        out = "".join(collected).strip()
        print(f"  [Editor←{label}] got {len(out)} chars", file=sys.stderr)
        return out
    finally:
        await client.close()
        await http.aclose()


class EditorExecutor(AgentExecutor):
    """Chains Researcher → Summarizer → own Claude call, all inside one executor."""

    def __init__(self) -> None:
        self.bedrock = AsyncAnthropicBedrock(aws_region=AWS_REGION)

    def _extract_topic(self, context: RequestContext) -> str:
        if not context.message or not context.message.parts:
            return ""
        return (context.message.parts[0].text or "").strip()

    async def execute(
        self, context: RequestContext, event_queue: EventQueue
    ) -> None:
        topic = self._extract_topic(context) or "the Agent2Agent protocol"
        print(f"[Editor] compose topic={topic!r}", file=sys.stderr)

        facts = await call_peer_agent(RESEARCHER_BASE_URL, topic, "Researcher")
        summary = await call_peer_agent(SUMMARIZER_BASE_URL, facts, "Summarizer")

        user_content = (
            f"Topic: {topic}\n\n"
            f"Facts:\n{facts}\n\n"
            f"Summary: {summary}"
        )
        result = await self.bedrock.messages.create(
            model=BEDROCK_MODEL_ID,
            max_tokens=400,
            system=COMPOSE_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_content}],
        )
        brief = result.content[0].text if result.content else "(no content)"

        response = Message(
            message_id=str(uuid.uuid4()),
            context_id=context.context_id,
            role=Role.ROLE_AGENT,
            parts=[Part(text=brief)],
        )
        await event_queue.enqueue_event(response)

    async def cancel(
        self, context: RequestContext, event_queue: EventQueue
    ) -> None:
        raise NotImplementedError("cancel not supported")


def build_agent_card() -> AgentCard:
    return AgentCard(
        name="Editor",
        description=(
            "Given a topic, composes an editorial brief by calling Researcher "
            "and Summarizer as A2A peers, then synthesizing with Claude."
        ),
        version="0.1.0",
        default_input_modes=["text"],
        default_output_modes=["text"],
        capabilities=AgentCapabilities(streaming=False),
        supported_interfaces=[
            AgentInterface(protocol_binding="JSONRPC", url=RPC_URL),
        ],
        skills=[
            AgentSkill(
                id="compose",
                name="Compose",
                description=(
                    "Produce a 3-line editorial brief (headline, summary, takeaway) "
                    "about a topic by consulting peer agents."
                ),
                tags=["compose", "editorial", "agent-to-agent"],
                examples=["Compose a brief on octopuses", "Brief on A2A protocol"],
            ),
        ],
    )


def main() -> None:
    agent_card = build_agent_card()

    request_handler = DefaultRequestHandler(
        agent_executor=EditorExecutor(),
        task_store=InMemoryTaskStore(),
        agent_card=agent_card,
    )

    routes = [
        *create_agent_card_routes(agent_card),
        *create_jsonrpc_routes(request_handler, rpc_url=RPC_PATH),
    ]
    app = Starlette(routes=routes)

    print(f"Agent C (Editor) listening on http://{HOST}:{PORT}")
    print(f"  Card:     http://{HOST}:{PORT}/.well-known/agent-card.json")
    print(f"  JSON-RPC: {RPC_URL}")
    print(f"  Peers:    {RESEARCHER_BASE_URL} (Researcher), {SUMMARIZER_BASE_URL} (Summarizer)")
    print(f"  Model:    {BEDROCK_MODEL_ID} in {AWS_REGION}")
    uvicorn.run(app, host=HOST, port=PORT)


if __name__ == "__main__":
    main()
