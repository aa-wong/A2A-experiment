# A2A Experiment

Three agents that discover each other and talk using Google's [Agent2Agent (A2A) protocol](https://a2a-protocol.org), with two execution modes: orchestrator-mediated chain (M5) and direct agent-to-agent (M7). Mixed languages on purpose — the same protocol on the wire, different SDKs on each end.

- **Agent A — Researcher** (Python, `:8001`): given a topic, returns 3 bullet facts via Claude Sonnet 4.6 on AWS Bedrock. **Streams** tokens as they arrive (M6).
- **Agent B — Summarizer** (TypeScript, `:8002`): given a block of text, returns a one-sentence summary.
- **Agent C — Editor** (Python, `:8003`): given a topic, composes a 3-line editorial brief by calling Researcher and Summarizer *as an A2A client from inside its own executor*, then synthesizing with its own Bedrock call.
- **Orchestrator** (Python): either chains A → B directly (M5), or makes a single call to C and lets C cascade to A + B (M7, via `--via-editor`).

## Repo layout

```
researcher-py/      Agent A — Python A2A server + Bedrock
summarizer-ts/      Agent B — TypeScript A2A server + Bedrock
editor-py/          Agent C — Python A2A server that is also an A2A client (M7)
orchestrator-py/    Orchestrator — M5 chain (A→B) and M7 mode (→ C → A,B)
smoke-tests/        Standalone Bedrock smoke tests (no A2A)
docs/PLAN.md        Live planning doc (milestones, rationale)
.claude/snapshots/  LLM context handoff notes (gitignored)
```

## Prerequisites

- **Python 3.10+** with [`uv`](https://docs.astral.sh/uv/) installed
- **Node.js 18+** with `npm`
- **AWS credentials** in your default credential chain (env vars, `~/.aws/credentials`, or SSO) with Bedrock access
- Access to the `us.anthropic.claude-sonnet-4-6` inference profile in `us-west-2`

## Setup

1. Copy the env template and confirm the model ID:
   ```bash
   cp .env.example .env
   ```
   Default contents (edit if your region/model differs):
   ```
   AWS_REGION=us-west-2
   BEDROCK_MODEL_ID=us.anthropic.claude-sonnet-4-6
   ```

2. Install dependencies for each component (first run only — `uv sync` and `npm install` are idempotent):
   ```bash
   cd researcher-py && uv sync && cd ..
   cd summarizer-ts && npm install && cd ..
   cd editor-py && uv sync && cd ..
   cd orchestrator-py && uv sync && cd ..
   ```

## Smoke test (optional — verify Bedrock creds before A2A)

```bash
# Python
cd smoke-tests/python && uv run bedrock_smoke.py

# TypeScript
cd smoke-tests/typescript && npm install && npm start
```

Both should print a short response from Claude. If either fails, fix your AWS creds / region before proceeding.

## Run the full chain

You need **three terminals**. Start both agents first, then run the orchestrator.

### Terminal 1 — Agent A (Researcher)
```bash
cd researcher-py
uv run server.py
```
Listens on `http://127.0.0.1:8001`. Card at `http://127.0.0.1:8001/.well-known/agent-card.json`.

### Terminal 2 — Agent B (Summarizer)
```bash
cd summarizer-ts
npm start
```
Listens on `http://localhost:8002`. Card at `http://localhost:8002/.well-known/agent-card.json`.

### Terminal 3 — Orchestrator
```bash
cd orchestrator-py
uv run orchestrator.py "octopuses"
# or, with the default topic:
uv run orchestrator.py
```

You should see three phases printed:
1. Agent Card discovery for both agents
2. Agent A called with the topic → 3 bullet facts (printed live, token-by-token, as they stream in via `message/stream`)
3. Agent B called with A's output → one-sentence summary (one-shot — Summarizer doesn't stream)

…followed by a final JSON blob of `{topic, facts, summary}`.

The streaming step prints something like:

```
← [A] event: status_update
  [A] status -> TASK_STATE_SUBMITTED
← [A] event: status_update
  [A] status -> TASK_STATE_WORKING
← [A] event: artifact_update (streaming)
  [A] - Octopuses have three hearts and blue, copper-based blood…
  [A] - …
← [A] event: status_update
  [A] status -> TASK_STATE_COMPLETED
```

That's the M6 milestone: the same `client.send_message(...)` call auto-routes through `message/stream` because the Researcher's Agent Card now advertises `capabilities.streaming = true`.

### M7 mode — agent-to-agent via Editor

Start Agent C as well (in a fourth terminal), then invoke the orchestrator with `--via-editor`:

```bash
# Terminal 4 — Agent C (Editor)
cd editor-py && uv run server.py

# In the orchestrator terminal:
uv run orchestrator.py "octopuses" --via-editor
```

The orchestrator makes a **single** A2A call to Editor. Editor itself acts as an A2A client, calling Researcher and Summarizer from inside its executor, then synthesizes a headline/summary/takeaway brief with its own Bedrock call. Watch Editor's stderr — you'll see `[Editor→Researcher]` and `[Editor→Summarizer]` lines confirming the peer calls.

## Test individual agents (without the orchestrator)

### Agent A directly
```bash
# terminal 1: cd researcher-py && uv run server.py
# terminal 2:
uv run researcher-py/test_client.py "octopuses"
```

### Agent B directly
```bash
# terminal 1: cd summarizer-ts && npm start
# terminal 2:
cd summarizer-ts && npm run test-client
```

### Inspect the Agent Cards
```bash
curl -s http://localhost:8001/.well-known/agent-card.json | jq
curl -s http://localhost:8002/.well-known/agent-card.json | jq
```

Note the two cards look structurally different — Python's `a2a-sdk` emits `supportedInterfaces` + an auto-filled `preferredTransport`, while TypeScript's `@a2a-js/sdk` emits `additionalInterfaces` with a `transport` field. Both are valid A2A. Clients should key off the top-level `url` and `skills`, which are stable across SDKs.

## Troubleshooting

- **`Missing AWS_REGION or BEDROCK_MODEL_ID`** — `.env` isn't in the repo root, or wasn't copied from `.env.example`.
- **`AccessDeniedException` from Bedrock** — your IAM principal lacks `bedrock:InvokeModel` on the inference profile, or you're in the wrong region.
- **Orchestrator prints cards but stops before calling Agent A** — you're running the stale M2-era copy in `graphify-out/orchestrator-py/`. Use `orchestrator-py/` at the repo root instead.
- **`ConnectionRefusedError`** — one of the agents isn't running. Check terminals 1 and 2 are still alive.

## Stack notes

- Python A2A: `a2a-sdk[http-server,grpc]>=1.0.0` (server) / `a2a-sdk[grpc]>=1.0.0` (client). Types live in `a2a.types.a2a_pb2` (protobuf), not `a2a.types`.
- TypeScript A2A: `@a2a-js/sdk` with Express.
- Bedrock: `anthropic[bedrock]` (Python) / `@anthropic-ai/bedrock-sdk` (TS). AWS SigV4 is handled by the SDKs via your default credential chain.
