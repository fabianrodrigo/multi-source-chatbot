# Practical Challenge: Multi-Source Chatbot with Intelligent Agent Orchestration

## Intro

Your mission is to design and build a chatbot capable of answering questions and performing actions — intelligently deciding when to retrieve information and when to invoke external tools.

You may choose any use case: an internal assistant, a project manager helper, a contractor assignment bot, or anything else.

 

## Informational Queries (RAG + Knowledge Graph + Centralized Agent Flow)
For user questions that seek information, your agent must automatically gather and synthesize data from multiple sources:

## Documents or text corpora → via RAG
Structured facts and entity relationships → via Knowledge Graph (KG)
These informational queries must always flow through a centralized graph/agent pipeline, capable of combining RAG and KG results.

## Valid orchestration options (choose any):

- LangGraph
- LangChain (ReAct-style agents, tool-calling agents, custom graphs, etc.)
- CrewAI
- Any equivalent framework capable of coordinating multi-step reasoning and tool use

The agent must decide autonomously when a query is informational.

No keyword-based routing or if/else logic is allowed.

## Action Requests (Mandatory MCP Server Integration)
For queries where the user requests the system to perform an action — e.g., updating a record, assigning something, triggering a workflow — the agent must call an action tool implemented through an MCP Server.

## Requirements:

- You must implement an MCP Server exposing one or more tools
- The agent must automatically decide when to call the MCP tool
- The MCP Server must not be part of the informational graph (RAG/KG)
- Actions and informational queries must remain strictly separated
- The agent should adapt to new MCP tools without modifying decision logic
- The MCP Server is the only valid mechanism for executing actions.


## User Interface
You may use any existing chat UI, as long as it connects to your agent without requiring custom frontend development.

## Allowed options include:

- LangChain Agent Chat UI (recommended)
- LangGraph Chat UI
- Gradio
- Terminal chat interfaces
- Any ready-made chat UI that forwards messages and prints responses
- The UI must remain passive:

the agent decides whether to invoke the informational graph or the MCP Server.

## Optional (inside this point) — MCP Server as external integration

As an extension, you may optionally expose your solution as an MCP Server that can be consumed by clients such as:

- GitHub Copilot
- VS Code MCP
- Other MCP-enabled interfaces
- This is optional and not required unless you want broader integration.


## Evaluation Criteria

Your solution is considered valid if:

- Informational queries go through a centralized RAG + KG agent flow
- Action requests are always executed through an MCP Server
- The agent selects between “informational” vs. “action” routes autonomously
- No manual conditional logic (if/else, keyword matching, etc.)
- Architecture is modular, extensible, and tools can be added without modifying routing logic
- The MCP Server handles all actions and uses correct MCP schemas

# Local setup

The plan and progress are in [docs/tasks.md](docs/tasks.md).

## Requirements

- Docker Desktop
- [uv](https://docs.astral.sh/uv/), which installs the right Python version
- Ollama with `qwen3.8:27b` and `bge-m3`, on this computer or on another one in the local network

## 1. Prepare Ollama

Follow [docs/ollama.md](docs/ollama.md).

## 2. Configure

```bash
cp .env.example .env
```

Fill in the empty values in `.env`: `LLM_BASE_URL`, `EMBEDDINGS_BASE_URL` and `NEO4J_PASSWORD`. Set the password before the first start: Neo4j only applies it when its volume is created.

## 3. Start the databases

```bash
docker compose up -d --wait
```

Neo4j Browser is available at http://localhost:7474. `docker compose down` stops the databases and keeps their data; adding `-v` deletes it.

## 4. Check the setup

```bash
uv run python scripts/check_infra.py
```

It checks both databases, the embeddings and the LLM's tool calling, with and without thinking. Every check must show `[OK]`. It takes about two minutes.

## 5. Start the Knowledge API

```bash
uv sync --all-packages
uv run --package knowledge-api uvicorn knowledge_api.main:create_app --factory --port 8001 --reload
```

Open http://localhost:8001/docs to try every endpoint from the browser, and http://localhost:8001/health to check its dependencies.

## 6. Load the sample data

With the API running, in another terminal:

```bash
uv run python scripts/seed.py
```

The data and some questions to test are described in [data/README.md](data/README.md).

## 7. Ask questions

With the databases running and the sample data loaded:

```bash
uv run --package agent python scripts/ask.py "Who can lead the facade work on Riverside Tower?"
```

Add `--details` to see the passages found, the query written by the model and the time of each step.

The same questions can be sent over HTTP. Start the server:

```bash
cd services/agent
uv run --package agent langgraph dev --no-browser
```

And send a question from another terminal:

```bash
curl -s http://localhost:2024/runs/wait \
  -H 'Content-Type: application/json' \
  -d '{"assistant_id": "informational", "input": {"question": "Who has the Welding skill?"}}'
```

## 8. Execute actions

With the Knowledge API running, start the MCP Server in another terminal:

```bash
uv run --package mcp-server uvicorn mcp_server.main:create_app --factory --port 8002
```

And try an action. It does not need Ollama:

```bash
curl -s http://localhost:8002/mcp \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "assign_contractor", "arguments": {"contractor": "Emma Wilson", "project": "Harbor Bridge"}}}'
```

The other actions are `update_project_status` and `report_incident`. They are described in [docs/t4-mcp-server.md](docs/t4-mcp-server.md).

# Tests

The tests use Playwright to call each service over HTTP. They start temporary databases in Docker, so they never touch your data.

```bash
cd services/knowledge-api    # or services/agent, or services/mcp-server
uv run --package knowledge-api pytest                  # with an imitated Ollama
uv run --package knowledge-api pytest --ollama real    # with the Ollama server in .env
```

In the other folders, use `--package agent` or `--package mcp-server`. In `services/agent`, `--ollama real` evaluates the answers of the real model to the sample questions.
