// M1 smoke test: prove Claude Sonnet 4.6 is callable via AWS Bedrock from TypeScript.
//
// Run from smoke-tests/typescript/:
//     npm install
//     npm start
//
// Success criteria: a short text response from Claude and non-zero token usage.

import { config as loadEnv } from 'dotenv';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';
import AnthropicBedrock from '@anthropic-ai/bedrock-sdk';

const here = dirname(fileURLToPath(import.meta.url));
const repoRoot = resolve(here, '..', '..');
loadEnv({ path: resolve(repoRoot, '.env') });

const region = process.env.AWS_REGION;
const modelId = process.env.BEDROCK_MODEL_ID;

if (!region || !modelId) {
  console.error('Missing AWS_REGION or BEDROCK_MODEL_ID in .env');
  process.exit(1);
}

console.log(`→ Calling Bedrock in ${region} with model ${modelId}\n`);

const client = new AnthropicBedrock({ awsRegion: region });

const resp = await client.messages.create({
  model: modelId,
  max_tokens: 200,
  messages: [
    {
      role: 'user',
      content: "In one sentence, confirm you're Claude and you're running on AWS Bedrock.",
    },
  ],
});

console.log('← Response:');
const firstBlock = resp.content[0];
if (firstBlock.type === 'text') {
  console.log(firstBlock.text);
}
console.log(
  `\n[stop_reason=${resp.stop_reason}, ` +
    `input_tokens=${resp.usage.input_tokens}, ` +
    `output_tokens=${resp.usage.output_tokens}]`,
);
