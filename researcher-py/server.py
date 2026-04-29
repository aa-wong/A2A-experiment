"""Agent A — Researcher. M6: streaming via message/stream.

Serves an A2A agent card at /.well-known/agent-card.json and a `research`
skill that calls Claude Sonnet 4.6 via AWS Bedrock to produce 3 short facts
about whatever topic the caller sends in.

Now streams tokens: as Bedrock yields each delta, the executor enqueues a
TaskArtifactUpdateEvent (append=True). Final chunk has last_chunk=True, and
the task transitions submitted → working → completed. Clients that talk to
the streaming endpoint see tokens arrive incrementally; non-streaming clients
still get a coherent final result via the task store.
"""
import os
import sys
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
from a2a.server.tasks.task_updater import TaskUpdater
from a2a.types.a2a_pb2 import (
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    AgentSkill,
    Part,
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

ARTIFACT_NAME = "research-facts"


class ResearcherExecutor(AgentExecutor):
    """Streams Claude Sonnet 4.6 deltas via Bedrock as A2A artifact updates."""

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

        updater = TaskUpdater(
            event_queue=event_queue,
            task_id=context.task_id,
            context_id=context.context_id,
        )
        await updater.submit()
        await updater.start_work()
        print(f"[Researcher] streaming task={context.task_id} topic={topic!r}", file=sys.stderr)

        # Pin a single artifact_id across all chunks so the client can stitch
        # them into one logical artifact.
        artifact_id = f"{context.task_id}-facts"
        chunk_count = 0

        try:
            async with self.bedrock.messages.stream(
                model=BEDROCK_MODEL_ID,
                max_tokens=400,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": topic}],
            ) as stream:
                async for delta in stream.text_stream:
                    if not delta:
                        continue
                    chunk_count += 1
                    await updater.add_artifact(
                        parts=[Part(text=delta)],
                        artifact_id=artifact_id,
                        name=ARTIFACT_NAME,
                        append=True,
                    )
        except Exception as exc:
            await updater.failed()
            print(f"[Researcher] stream failed: {exc!r}", file=sys.stderr)
            raise

        # Empty terminal chunk so the client sees `last_chunk=True`.
        await updater.add_artifact(
            parts=[Part(text="")],
            artifact_id=artifact_id,
            name=ARTIFACT_NAME,
            append=True,
            last_chunk=True,
        )
        await updater.complete()
        print(f"[Researcher] done task={context.task_id} chunks={chunk_count}", file=sys.stderr)

    async def cancel(
        self, context: RequestContext, event_queue: EventQueue
    ) -> None:
        raise NotImplementedError("cancel not supported")


def build_agent_card() -> AgentCard:
    return AgentCard(
        name="Researcher",
        description="Given a topic, returns 3 short facts (via Claude on Bedrock, streamed).",
        version="0.3.0",
        default_input_modes=["text"],
        default_output_modes=["text"],
        capabilities=AgentCapabilities(streaming=True),
        supported_interfaces=[
            AgentInterface(protocol_binding="JSONRPC", url=RPC_URL),
        ],
        skills=[
            AgentSkill(
                id="research",
                name="Research",
                description="Return 3 short facts about a topic (streamed token-by-token).",
                tags=["research", "facts", "streaming"],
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
    print(f"  Streaming: enabled (message/stream)")
    print(f"  Model:    {BEDROCK_MODEL_ID} in {AWS_REGION}")
    uvicorn.run(app, host=HOST, port=PORT)


if __name__ == "__main__":
    main()
