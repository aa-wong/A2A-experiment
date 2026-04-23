"""Agent A — Researcher. M3: real Bedrock-backed research.

Serves an A2A agent card at /.well-known/agent-card.json and a `research`
skill that calls Claude Sonnet 4.6 via AWS Bedrock to produce 3 short facts
about whatever topic the caller sends in.
"""
import os
import uuid
from pathlib import Path

import uvicorn
from anthropic import AsyncAnthropicBedrock
from dotenv import load_dotenv
from starlette.applications import Starlette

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
)

repo_root = Path(__file__).resolve().parents[1]
load_dotenv(repo_root / ".env")

HOST = "127.0.0.1"
PORT = 8001
RPC_PATH = "/a2a/jsonrpc"
RPC_URL = f"http://{HOST}:{PORT}{RPC_PATH}"

AWS_REGION = os.environ["AWS_REGION"]
BEDROCK_MODEL_ID = os.environ["BEDROCK_MODEL_ID"]

SYSTEM_PROMPT = (
    "You are a research assistant. Given a topic, return exactly 3 concise "
    "bullet-point facts. Use '- ' at the start of each bullet. Nothing else."
)


class ResearcherExecutor(AgentExecutor):
    """Calls Claude Sonnet 4.6 via Bedrock to produce 3 bullet facts about a topic."""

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

        result = await self.bedrock.messages.create(
            model=BEDROCK_MODEL_ID,
            max_tokens=400,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": topic}],
        )
        text = result.content[0].text if result.content else "(no content)"

        response = Message(
            message_id=str(uuid.uuid4()),
            context_id=context.context_id,
            role=Role.ROLE_AGENT,
            parts=[Part(text=text)],
        )
        await event_queue.enqueue_event(response)

    async def cancel(
        self, context: RequestContext, event_queue: EventQueue
    ) -> None:
        raise NotImplementedError("cancel not supported")


def build_agent_card() -> AgentCard:
    return AgentCard(
        name="Researcher",
        description="Given a topic, returns 3 short facts (via Claude on Bedrock).",
        version="0.2.0",
        default_input_modes=["text"],
        default_output_modes=["text"],
        capabilities=AgentCapabilities(streaming=False),
        supported_interfaces=[
            AgentInterface(protocol_binding="JSONRPC", url=RPC_URL),
        ],
        skills=[
            AgentSkill(
                id="research",
                name="Research",
                description="Return 3 short facts about a topic.",
                tags=["research", "facts"],
                examples=["Tell me about octopuses", "Facts on Go generics"],
            ),
        ],
    )


def main() -> None:
    agent_card = build_agent_card()

    request_handler = DefaultRequestHandler(
        agent_executor=ResearcherExecutor(),
        task_store=InMemoryTaskStore(),
        agent_card=agent_card,
    )

    routes = [
        *create_agent_card_routes(agent_card),
        *create_jsonrpc_routes(request_handler, rpc_url=RPC_PATH),
    ]
    app = Starlette(routes=routes)

    print(f"Agent A (Researcher) listening on http://{HOST}:{PORT}")
    print(f"  Card:     http://{HOST}:{PORT}/.well-known/agent-card.json")
    print(f"  JSON-RPC: {RPC_URL}")
    print(f"  Model:    {BEDROCK_MODEL_ID} in {AWS_REGION}")
    uvicorn.run(app, host=HOST, port=PORT)


if __name__ == "__main__":
    main()
