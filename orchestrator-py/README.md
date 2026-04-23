# Orchestrator (Python)

M5: discovers Agent A (Researcher, `:8001`) and Agent B (Summarizer, `:8002`), then chains them — A's 3 facts about a topic become B's input, B returns a one-sentence summary.

## Prereqs

Both agents must already be running in separate terminals:

```bash
# terminal 1
cd researcher-py && uv run server.py

# terminal 2
cd summarizer-ts && npm start
```

## Run the chain

```bash
cd orchestrator-py
uv run orchestrator.py "octopuses"
# or, with the default topic:
uv run orchestrator.py
```

You'll see three phases printed: card discovery, Agent A's call (facts), Agent B's call (summary), and a final JSON blob with the full chain result.
