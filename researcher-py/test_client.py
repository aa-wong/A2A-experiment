"""Test client for Agent A — Researcher.

Sends a real A2A `message/send` (or `message/stream`, when the agent advertises
streaming in its card) JSON-RPC call to the running Researcher server using the
a2a-sdk client, then prints each event as it arrives.

With M6 streaming, you should see:
    ← event: status_update -> TASK_STATE_SUBMITTED
    ← event: status_update -> TASK_STATE_WORKING
    ← event: artifact_update          (deltas printed inline, no newline)
    ...
    ← event: status_update -> TASK_STATE_COMPLETED

Run from the repo root (Agent A must already be running on :8001):
    uv run researcher-py/test_client.py "octopuses"
    uv run researcher-py/test_client.py        # defaults to "the A2A protocol"
"""
import asyncio
import sys
import uuid

from a2a.client import create_client
from a2a.types.a2a_pb2 import Message, Part, Role, SendMessageRequest, TaskState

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

        in_stream = False  # are we mid-artifact (don't double-print event headers)
        async for event in client.send_message(request):
            kind = event.WhichOneof("payload")
            if kind == "artifact_update":
                if not in_stream:
                    print("← event: artifact_update (streaming)")
                    print("  ", end="", flush=True)
                    in_stream = True
                for part in event.artifact_update.artifact.parts:
                    if part.text:
                        print(part.text, end="", flush=True)
                if event.artifact_update.last_chunk:
                    print()  # final newline
                    in_stream = False
                continue

            # any non-artifact event: close the streaming line if open
            if in_stream:
                print()
                in_stream = False

            print(f"← event: {kind}")
            if kind == "message":
                for part in event.message.parts:
                    if part.text:
                        print(part.text)
            elif kind == "task":
                state_name = TaskState.Name(event.task.status.state)
                print(f"  task id={event.task.id} state={state_name}")
            elif kind == "status_update":
                state_name = TaskState.Name(event.status_update.status.state)
                print(f"  status -> {state_name}")
    finally:
        await client.close()


if __name__ == "__main__":
    topic = sys.argv[1] if len(sys.argv) > 1 else "the Agent2Agent protocol"
    asyncio.run(main(topic))
