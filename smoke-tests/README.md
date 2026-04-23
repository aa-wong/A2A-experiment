# M1 — Bedrock Smoke Tests

Throwaway scripts that prove our AWS Bedrock setup works *before* we tangle it up with A2A protocol code. Each script makes one call to Claude Sonnet 4.6 and prints the response.

## Prereqs

- AWS credentials configured (env vars, `~/.aws/credentials`, or SSO)
- Claude model access enabled in Bedrock for `us-west-2`
- A `.env` file at the repo root (copy from `.env.example`)

## Python

```bash
# from the repo root
uv run smoke-tests/python/bedrock_smoke.py
```

`uv` reads the inline PEP 723 script metadata and auto-installs `anthropic` + `python-dotenv` in an ephemeral env. No separate `uv init` needed.

## TypeScript

```bash
cd smoke-tests/typescript
npm install
npm start
```

Uses `tsx` to run the TypeScript directly (no build step).

## What success looks like

Either script should print:
1. A "Calling Bedrock in ..." line confirming the region + model ID
2. A one-sentence response from Claude
3. A `[stop_reason=end_turn, input_tokens=..., output_tokens=...]` footer

## Common failures

| Symptom | Likely cause |
|---|---|
| `AccessDeniedException: You don't have access to the model` | Model access not enabled in the Bedrock console for this region |
| `NoCredentialsError` / `CredentialsError` | AWS credential chain not finding anything — check `aws sts get-caller-identity` |
| `ValidationException: Invocation of model ID ... isn't supported` | Wrong model ID in `.env`, or wrong region |
| `ResourceNotFoundException` | Model ID typo, or trying to hit a model in a region where it isn't provisioned |

If the smoke test works in **both** languages, M1 is done and we move to M2 (A2A scaffolding).
