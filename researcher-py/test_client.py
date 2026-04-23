"""Test client for Agent A — Researcher.

Sends a real A2A `message/send` JSON-RPC call to the running Researcher server
using the a2a-sdk client, then prints the streamed response events.

Run from the repo root (Agent A must already be running on :8001):
    uv run researcher-py/test_client.py "octopuses"
    uv run researcher-py/test_client.py        # defaults to "the A2A protocol"
"""
import asyncio
import sys
import uuid

from a2a.client import create_client
from a2a.types.a2a_pb2 import Message, Part, Role, SendMessageRequest

AGENT_BASE_URL = "http://localhost:8001"


async def main(topic: str) -> None:
    client = await create_client(AGENT_BASE_URL)
    try:
        request = SendMessageRequest(
            message=Message(
                message_id=str(uuid.uuid4()),
                role=Role.ROLE_USER,
                parts=[Part(text=topic)],
            ),
        )

        print(f"→ Sending message to Agent A @ {AGENT_BASE_URL}")
        print(f"  topic: {topic!r}")
        print()

        async for event in client.send_message(request):
            kind = event.WhichOneof("payload")
            print(f"← event: {kind}")
            if kind == "message":
                for part in event.message.parts:
                    if part.text:
                        print(part.text)
            elif kind == "task":
                print(f"  task id={event.task.id} state={event.task.status.state}")
            elif kind == "status_update":
                print(f"  status -> {event.status_update.status.state}")
            elif kind == "artifact_update":
                for part in event.artifact_update.artifact.parts:
                    if part.text:
                        print(part.text)
    finally:
        await client.close()


if __name__ == "__main__":
    topic = sys.argv[1] if len(sys.argv) > 1 else "the Agent2Agent protocol"
    asyncio.run(main(topic))
