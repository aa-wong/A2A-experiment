# Agent B — Summarizer (TypeScript)

M4: real Bedrock-backed `summarize` skill. Given a block of text, returns a one-sentence summary via Claude Sonnet 4.6.

## Run

```bash
cd summarizer-ts
npm install
npm start
```

Listens on `http://localhost:8002`. Agent Card at `http://localhost:8002/.well-known/agent-card.json`. Reads `AWS_REGION` and `BEDROCK_MODEL_ID` from the repo-root `.env`.

## Verify the Agent Card

```bash
curl -s http://localhost:8002/.well-known/agent-card.json | jq
```

## Send a real summarize request

With the server running, in another terminal:
```bash
cd summarizer-ts
npm run test-client -- "Long paragraph of text to summarize..."
# or with no arg, uses a sample paragraph
npm run test-client
```

## Note — card shape differs from the Python agent

The TypeScript SDK puts `url` at the top level and extra transports in `additionalInterfaces`. The Python SDK uses `supportedInterfaces` as a list with `AgentInterface` objects. Same wire protocol, different idioms — clients that read `url` + `skills` work against either.
