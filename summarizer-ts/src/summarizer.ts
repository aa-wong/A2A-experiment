// Agent B - Summarizer. M4: real Bedrock-backed summaries.
//
// Serves an A2A agent card at /.well-known/agent-card.json and a `summarize`
// skill that calls Claude Sonnet 4.6 via AWS Bedrock to produce a one-sentence
// summary of whatever text the caller sends in.

import { config as loadEnv } from 'dotenv';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';
import express from 'express';
import { v4 as uuidv4 } from 'uuid';
import AnthropicBedrock from '@anthropic-ai/bedrock-sdk';
import { AgentCard, Message, AGENT_CARD_PATH } from '@a2a-js/sdk';
import {
  AgentExecutor,
  RequestContext,
  ExecutionEventBus,
  DefaultRequestHandler,
  InMemoryTaskStore,
} from '@a2a-js/sdk/server';
import {
  agentCardHandler,
  jsonRpcHandler,
  UserBuilder,
} from '@a2a-js/sdk/server/express';

const here = dirname(fileURLToPath(import.meta.url));
const repoRoot = resolve(here, '..', '..');
loadEnv({ path: resolve(repoRoot, '.env') });

const AWS_REGION = process.env.AWS_REGION;
const BEDROCK_MODEL_ID = process.env.BEDROCK_MODEL_ID;
if (!AWS_REGION || !BEDROCK_MODEL_ID) {
  throw new Error('Missing AWS_REGION or BEDROCK_MODEL_ID in .env');
}

const HOST = 'localhost';
const PORT = 8002;
const JSONRPC_PATH = '/a2a/jsonrpc';

const SYSTEM_PROMPT =
  'You are a summarization assistant. Given a block of text, return a single ' +
  'one-sentence summary. No preamble, no quotes — just the summary sentence.';

const summarizerCard: AgentCard = {
  name: 'Summarizer',
  description: 'Given a block of text, returns a one-sentence summary (via Claude on Bedrock).',
  protocolVersion: '0.3.0',
  version: '0.2.0',
  url: `http://${HOST}:${PORT}${JSONRPC_PATH}`,
  skills: [
    {
      id: 'summarize',
      name: 'Summarize',
      description: 'Return a one-sentence summary of the input text.',
      tags: ['summarize', 'condense'],
    },
  ],
  capabilities: { pushNotifications: false },
  defaultInputModes: ['text'],
  defaultOutputModes: ['text'],
  additionalInterfaces: [
    { url: `http://${HOST}:${PORT}${JSONRPC_PATH}`, transport: 'JSONRPC' },
  ],
};

const bedrock = new AnthropicBedrock({ awsRegion: AWS_REGION });

function extractText(msg: Message): string {
  for (const part of msg.parts ?? []) {
    if (part.kind === 'text' && part.text) return part.text;
  }
  return '';
}

class SummarizerExecutor implements AgentExecutor {
  async execute(
    requestContext: RequestContext,
    eventBus: ExecutionEventBus,
  ): Promise<void> {
    const input = extractText(requestContext.userMessage).trim() || 'Hello world.';

    const resp = await bedrock.messages.create({
      model: BEDROCK_MODEL_ID!,
      max_tokens: 400,
      system: SYSTEM_PROMPT,
      messages: [{ role: 'user', content: input }],
    });

    const firstBlock = resp.content[0];
    const summary = firstBlock?.type === 'text' ? firstBlock.text : '(no content)';

    const response: Message = {
      kind: 'message',
      messageId: uuidv4(),
      role: 'agent',
      parts: [{ kind: 'text', text: summary }],
      contextId: requestContext.contextId,
    };

    eventBus.publish(response);
    eventBus.finished();
  }

  cancelTask = async (): Promise<void> => {};
}

const requestHandler = new DefaultRequestHandler(
  summarizerCard,
  new InMemoryTaskStore(),
  new SummarizerExecutor(),
);

const app = express();
app.use(`/${AGENT_CARD_PATH}`, agentCardHandler({ agentCardProvider: requestHandler }));
app.use(
  JSONRPC_PATH,
  jsonRpcHandler({ requestHandler, userBuilder: UserBuilder.noAuthentication }),
);

app.listen(PORT, () => {
  console.log(`Agent B (Summarizer) listening on http://${HOST}:${PORT}`);
  console.log(`  Card:     http://${HOST}:${PORT}/${AGENT_CARD_PATH}`);
  console.log(`  JSON-RPC: http://${HOST}:${PORT}${JSONRPC_PATH}`);
  console.log(`  Model:    ${BEDROCK_MODEL_ID} in ${AWS_REGION}`);
});
