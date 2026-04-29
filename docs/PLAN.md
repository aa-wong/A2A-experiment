# A2A Protocol Experiment — Planning Doc

Goal: build a small, runnable experiment that demonstrates the A2A (Agent-to-Agent) protocol end-to-end, so we can understand it by touching it.

## What A2A actually is (quick recap)

A2A is an open protocol (originated at Google) for letting autonomous agents discover and talk to each other over HTTP. Three pillars:

1. **Discovery** — every agent exposes an "Agent Card" at a well-known URL (`/.well-known/agent-card.json`) describing its identity, skills, endpoints, and auth requirements.
2. **Communication** — clients talk to agents via JSON-RPC 2.0 over HTTP (methods like `message/send`, `tasks/get`, `tasks/cancel`).
3. **Task model** — interactions are modeled as tasks with lifecycle states (`submitted` → `working` → `completed` / `failed` / `canceled`), enabling both sync and long-running/streaming work.

A2A is transport-level — it doesn't care what's inside the agent (LLM, rules engine, human-in-the-loop). That's exactly what makes the interop interesting.

## Experiment shape

Two HTTP agents + one orchestrator.

```
┌─────────────┐     discover+call      ┌──────────────┐
│ Orchestrator│ ─────────────────────► │  Agent A     │
│  (client)   │                        │ "Researcher" │
└─────────────┘                        └──────────────┘
       │
       │  discover+call
       ▼
┌──────────────┐
│  Agent B     │
│ "Summarizer" │
└──────────────┘
```

### Agent A — "Researcher" (Python)
- **Skill**: given a topic string, return 3 bullet-point facts about it
- **Port**: 8001
- **Card URL**: `http://localhost:8001/.well-known/agent-card.json`
- **Stack**: `a2a-sdk` (Python) + `anthropic` SDK's `AnthropicBedrock` client

### Agent B — "Summarizer" (TypeScript)
- **Skill**: given a block of text, return a one-sentence summary
- **Port**: 8002
- **Card URL**: `http://localhost:8002/.well-known/agent-card.json`
- **Stack**: `@a2a-js/sdk` (Node/TS) + `@anthropic-ai/bedrock-sdk`

### Orchestrator (Python)
- Fetches Agent A's card → calls A with a topic → gets 3 bullets back
- Fetches Agent B's card → calls B with those bullets → gets a summary back
- Prints each step so we can see the protocol in action
- **Why Python for the orchestrator**: keeps the "client" side in one language; the interesting cross-language hop is server↔server at the protocol layer. Trivial to rewrite in TS later if you want to see the TS client API too.

> **Why mixed languages is the right call**: A2A's whole promise is that *language doesn't matter at the wire*. By putting each agent in a different stack, the experiment literally demonstrates that promise — if the orchestrator can talk to both without special-casing either, we've proven interop for real, not just in theory.

This exercises discovery (reading cards), synchronous communication (`message/send`), and interop (orchestrator treats each agent as a black box, knowing only what the card advertises).

## Open decisions

### 1. Agent "intelligence": Claude via Bedrock ✅

**Decision**: Claude, accessed via **AWS Bedrock** (not the direct Anthropic API).

Why Bedrock here:
- You're already an AWS shop / want to learn the Bedrock path
- Auth is AWS credentials, not an Anthropic API key
- The `anthropic` SDKs (both Python and TS) ship a Bedrock-native client, so the agent code looks ~identical to "normal" Anthropic usage — just a different client constructor

Prereqs (both languages):
- AWS credentials configured (`aws configure`, env vars, or SSO)
- Model access enabled in the Bedrock console for the chosen Claude model
- A region where the model is available (e.g. `us-east-1`, `us-west-2`)

Model IDs on Bedrock differ from the Anthropic API — they look like `anthropic.claude-sonnet-4-5-20250929-v1:0`, often accessed via cross-region inference profiles prefixed `us.` (e.g. `us.anthropic.claude-sonnet-4-5-20250929-v1:0`). We'll pin the exact ID once you've confirmed which model you have access to in your AWS account.

### 2. Language / SDK: mixed — Python + TypeScript ✅

**Decision**: Agent A in Python, Agent B in TypeScript. Orchestrator in Python.

This is the pedagogically best choice because it proves A2A's core claim (language-agnostic wire protocol). You'll touch:
- `a2a-sdk` (Python) — server side
- `@a2a-js/sdk` (TypeScript) — server side
- `a2a-sdk` client (Python) — from the orchestrator
- `anthropic` SDK's `AnthropicBedrock` (Python) — LLM calls in Agent A
- `@anthropic-ai/bedrock-sdk` (TypeScript) — LLM calls in Agent B

### 3. Transport / streaming

A2A supports:
- Plain request/response (`message/send`)
- Server-Sent Events streaming (`message/stream`)
- Push notifications via webhook (`tasks/pushNotificationConfig/*`)

**Recommendation**: Start with plain `message/send` only. If it's working and interesting, add streaming as a v2 to see token-by-token deltas flow.

**Decision**: _TBD_

### 4. Discovery mechanism

A2A discovery can happen via:
- Well-known URL (`/.well-known/agent-card.json`) — what we'll do
- Curated registries (out of scope for v1)
- Direct configuration (what the orchestrator uses to know where to look first)

For this experiment: orchestrator has hardcoded `localhost:8001` and `localhost:8002`, and pulls the cards from those roots. That's realistic — in practice you always have *some* bootstrap URL.

**Decision**: _Confirmed (hardcoded base URLs, cards fetched from well-known path)_

## Repo layout (proposed)

```
A2A-experiment/
├── docs/
│   └── PLAN.md                     ← this file
├── README.md                       ← how to run everything
├── .env.example                    ← AWS_REGION, AWS_PROFILE, BEDROCK_MODEL_ID
│
├── researcher-py/                  ← Agent A (Python)
│   ├── pyproject.toml              ← a2a-sdk, anthropic[bedrock], uvicorn
│   ├── researcher.py               ← the server
│   └── README.md                   ← run instructions for just this agent
│
├── summarizer-ts/                  ← Agent B (TypeScript)
│   ├── package.json                ← @a2a-js/sdk, @anthropic-ai/bedrock-sdk
│   ├── tsconfig.json
│   ├── src/
│   │   └── summarizer.ts           ← the server
│   └── README.md                   ← run instructions for just this agent
│
└── orchestrator-py/                ← the client that discovers+chains both
    ├── pyproject.toml              ← a2a-sdk (client only)
    └── orchestrator.py
```

Three separate projects on purpose — each can be run/installed/reasoned about independently. That mirrors how A2A works in the real world (agents are independently-deployed services).

## Milestones

1. **M1 — AWS Bedrock smoke test** ✅ **done** (2026-04-21). Both Python (`anthropic[bedrock]`) and TypeScript (`@anthropic-ai/bedrock-sdk@^0.28`) scripts successfully call Claude Sonnet 4.6 in us-west-2. See `smoke-tests/`.
2. **M2 — Scaffolding** ✅ **done** (2026-04-21). Both agents boot and serve valid Agent Cards at `/.well-known/agent-card.json`; orchestrator discovers both via `httpx`. Notable finding: Python and TS SDKs produce slightly different card JSON (Python: `supportedInterfaces` + `preferredTransport`; TS: `additionalInterfaces`) — both legal, orchestrator works against the stable fields (`url`, `skills`).
3. **M3 — Agent A (Python Researcher) standalone** ✅ **done** (2026-04-21). ResearcherExecutor now calls Claude Sonnet 4.6 via `AsyncAnthropicBedrock`, returns 3 bullet facts. `researcher-py/test_client.py` sends a real `message/send` JSON-RPC call via the a2a-sdk client and streams back a `Message` event.
4. **M4 — Agent B (TS Summarizer) standalone** ✅ **done** (2026-04-21). SummarizerExecutor calls Claude Sonnet 4.6 via `@anthropic-ai/bedrock-sdk`, returns one-sentence summaries. `summarizer-ts/src/test_client.ts` uses `@a2a-js/sdk`'s `ClientFactory.createFromUrl()` + `client.sendMessage()` (non-streaming) to hit the agent.
5. **M5 — Orchestrator chains them** ✅ **done** (2026-04-22). `uv run orchestrator.py "octopuses"` discovers both cards, calls A, feeds facts into B, prints `{topic, facts, summary}` JSON.
6. **M6 (stretch)** ✅ **done** (2026-04-24). Researcher now streams. Card advertises `capabilities.streaming=true`; executor uses `TaskUpdater` to drive the lifecycle (`submit → start_work → add_artifact(append=True)*N → add_artifact(last_chunk=True) → complete`) and `AsyncAnthropicBedrock.messages.stream()` to fan deltas into `TaskArtifactUpdateEvent`s. Orchestrator and `test_client.py` print the deltas inline so you see token-by-token arrival. The Python client's `send_message()` auto-routed to `message/stream` based on the card's `capabilities.streaming` flag — no client API change needed. Editor's internal client switched from `"\n".join(parts)` to `"".join(parts)` so streamed tokens accumulate cleanly during M7 cascades.
7. **M7 (stretch)** ✅ **done** (2026-04-23). Added Agent C (Editor, Python, `:8003`). Editor's `compose` skill acts as an A2A *client* from inside its own executor — discovers Researcher and Summarizer cards and calls them directly, then synthesizes a 3-line brief (headline / summary / takeaway) with its own Bedrock call. Orchestrator gained a `--via-editor` flag: one outbound A2A call cascades into three agents. Had to supply a longer-timeout httpx client via `ClientConfig(httpx_client=...)` — default httpx timeout is too short for a cascade of sequential LLM calls.

## Things I want us to actually *see* when it runs

- The raw Agent Card JSON (printed once per discovery)
- The JSON-RPC request body the orchestrator sends
- The JSON-RPC response body each agent returns
- Task IDs and state transitions

The goal is that after running this once, you can point at any piece of a real A2A trace and explain what it is.

## Locked-in decisions

- **Intelligence**: Claude via AWS Bedrock ✅
- **Languages**: Agent A Python, Agent B TypeScript, orchestrator Python ✅
- **AWS region**: `us-west-2` ✅
- **Bedrock model access**: already enabled ✅
- **Bedrock model**: Claude Sonnet 4.6, inference profile ID `us.anthropic.claude-sonnet-4-6` (bare ID — no date/version suffix; this is the current 2026 Bedrock naming convention) ✅
- **Config**: model ID, region, etc. live in a `.env` file (not hardcoded) ✅
- **AWS auth**: handled by Aaron (default credential chain — env vars / profile / SSO, all work) ✅
- **Python tooling**: `uv` preferred, `pip` acceptable fallback ✅
- **Node tooling**: npm (default) or bun — defaulting to **npm** for broadest compatibility with the A2A JS SDK; can switch to bun if we want ✅
- **Streaming**: stretch (M6) — v1 ships plain `message/send` ✅
- **Researcher topic**: generic — caller passes the topic at orchestration time ✅
- **Other A2A features** (auth, artifacts, multi-turn, push notifications): out of scope for v1 ✅

## Status

All blocking decisions resolved. Ready to begin M1 (Bedrock smoke test).
