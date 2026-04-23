# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "anthropic[bedrock]>=0.40.0",
#   "python-dotenv>=1.0.0",
# ]
# ///
"""M1 smoke test: prove Claude Sonnet 4.6 is callable via AWS Bedrock from Python.

Run from the repo root:
    uv run smoke-tests/python/bedrock_smoke.py

Success criteria: a short text response from Claude and non-zero token usage.
"""
import os
from pathlib import Path

from anthropic import AnthropicBedrock
from dotenv import load_dotenv

repo_root = Path(__file__).resolve().parents[2]
load_dotenv(repo_root / ".env")

region = os.environ["AWS_REGION"]
model_id = os.environ["BEDROCK_MODEL_ID"]

print(f"→ Calling Bedrock in {region} with model {model_id}\n")

client = AnthropicBedrock(aws_region=region)

resp = client.messages.create(
    model=model_id,
    max_tokens=200,
    messages=[
        {
            "role": "user",
            "content": "In one sentence, confirm you're Claude and you're running on AWS Bedrock.",
        }
    ],
)

print("← Response:")
print(resp.content[0].text)
print(
    f"\n[stop_reason={resp.stop_reason}, "
    f"input_tokens={resp.usage.input_tokens}, "
    f"output_tokens={resp.usage.output_tokens}]"
)
