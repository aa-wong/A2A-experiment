// Test client for Agent B - Summarizer.
//
// Sends a real A2A message/send call to the running Summarizer server using
// @a2a-js/sdk's ClientFactory, then prints the returned Message or Task.
//
// Run from summarizer-ts/ (Agent B must already be running on :8002):
//     npm run test-client -- "Long paragraph of text to summarize..."
//     npm run test-client                    # defaults to a sample paragraph

import { v4 as uuidv4 } from 'uuid';
import { ClientFactory } from '@a2a-js/sdk/client';
import type { Message } from '@a2a-js/sdk';

const AGENT_BASE_URL = 'http://localhost:8002';

const DEFAULT_TEXT =
  "The Agent2Agent (A2A) Protocol is an open standard that lets autonomous " +
  "agents discover each other via well-known Agent Card URLs and then " +
  "communicate over HTTP using JSON-RPC. Each agent advertises its skills " +
  "and preferred transports; clients consume only what the card promises, " +
  "so agents in different languages and frameworks can interoperate.";

async function main(text: string): Promise<void> {
  const factory = new ClientFactory();
  const client = await factory.createFromUrl(AGENT_BASE_URL);

  const userMessage: Message = {
    kind: 'message',
    messageId: uuidv4(),
    role: 'user',
    parts: [{ kind: 'text', text }],
  };

  console.log(`-> Sending message to Agent B @ ${AGENT_BASE_URL}`);
  console.log(`   input (${text.length} chars): ${text.slice(0, 80)}${text.length > 80 ? '...' : ''}`);
  console.log();

  const result = await client.sendMessage({ message: userMessage });

  console.log('<- result kind:', result.kind);
  if (result.kind === 'message') {
    for (const part of result.parts) {
      if (part.kind === 'text') console.log(part.text);
    }
  } else {
    console.log('Got a Task (unexpected for this stub):');
    console.log(JSON.stringify(result, null, 2));
  }
}

const text = process.argv[2] || DEFAULT_TEXT;
await main(text);
