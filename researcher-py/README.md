# Agent A — Researcher (Python)

M3: real Bedrock-backed `research` skill. Given a topic, returns 3 short facts via Claude Sonnet 4.6.

## Run

From the repo root:
```bash
cd researcher-py
uv run server.py
```

Listens on `http://localhost:8001`. Agent Card at `http://localhost:8001/.well-known/agent-card.json`. Reads `AWS_REGION` and `BEDROCK_MODEL_ID` from the repo-root `.env`.

## Verify the Agent Card

```bash
curl -s http://localhost:8001/.well-known/agent-card.json | jq
```

## Send a real research request

With the server running, in another terminal:
```bash
uv run researcher-py/test_client.py "octopuses"
```

You should see the A2A event stream (Message event containing 3 bullet facts from Claude).
