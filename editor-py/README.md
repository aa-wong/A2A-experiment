# Agent C — Editor (Python)

**M7 milestone: agent-to-agent.** Editor is itself an A2A server, but its `compose` skill acts as an A2A *client* from inside the executor — it calls Researcher (8001) and Summarizer (8002) directly, without an orchestrator. One A2A call to Editor cascades into two more, proving A2A's peer-to-peer claim.

## Port

`http://127.0.0.1:8003`

## Flow

```
caller ──► Editor ──► Researcher (via A2A)
                 └──► Summarizer (via A2A)
                 └──► Bedrock (direct) → composed brief
```

## Install and run

Both Researcher (8001) and Summarizer (8002) must already be running. Then:

```bash
cd editor-py
uv sync
uv run server.py
```

## Test it

From the orchestrator (one call, three agents involved):

```bash
cd orchestrator-py
uv run orchestrator.py "octopuses" --via-editor
```
