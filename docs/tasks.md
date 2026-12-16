# Technical Tasks

Plan for building the multi-source chatbot described in [readme.md](../readme.md) and running it locally.

**Use case:** contractor assignment assistant.

**Stack:** Python, LangGraph, FastAPI, FastMCP, `langchain-mcp-adapters`, `langchain-ollama`, Chroma, Neo4j, Docker, Agent Chat UI.

**LLM:** `qwen3.8:27b` on Ollama, running on another computer in the local network. No external AI providers.

**Embeddings:** `bge-m3` on the same Ollama server.

**Language:** English for code, docs and sample data.

**Data:** fictional sample data.

## Architecture

```
Agent Chat UI :3000
      │
Main agent (LangGraph) :2024
      ├── informational subgraph ── reads ──► Chroma :8000 + Neo4j :7687
      └── MCP client ──► MCP Server :8002
                              │ writes
                              ▼
                     Knowledge API :8001 ──► Chroma + Neo4j
```

The main agent and the informational subgraph call the LLM at `LLM_BASE_URL`, on the local network. The Knowledge API and the subgraph's retriever must use the same embeddings model.

Design rules:

- The LLM chooses between informing and acting through tool calling. No `if/else`, keyword matching or manual routing.
- The agent sees the informational subgraph as a single tool and discovers MCP tools dynamically.
- The MCP Server exposes actions only, never informational queries.
- The agent never calls the Knowledge API write endpoints directly. MCP is its only way to execute actions.

## Order

```
T1 → T2 → T3 and T4 (in parallel) → T5 → T6 → T7
```

## T1. Set up local infrastructure

**Detailed plan:** [t1-local-infrastructure.md](./t1-local-infrastructure.md)

**Depends on:** nothing

- [x] Initialize the git repo
- [x] Create `docker-compose` with Chroma (`:8000`) and Neo4j (`:7687`), using persistent volumes
- [x] Add `.env.example` with `LLM_BASE_URL`, `LLM_MODEL`, `LLM_CONTEXT_TOKENS`, `EMBEDDINGS_BASE_URL` and `EMBEDDINGS_MODEL`
- [ ] Prepare the Ollama computer, following [ollama.md](./ollama.md): both models, fixed IP and access from the local network only
- [x] Write a check script that verifies the LLM is reachable, calls tools correctly and returns embeddings
- [x] Pass the check script against the real Ollama server

**Done when:** both databases start with one command and keep their data after a restart, and the check script passes against the Ollama server.

## T2. Build the Knowledge API (`:8001`)

**Detailed plan:** [t2-knowledge-api.md](./t2-knowledge-api.md)

**Depends on:** T1

- [x] Define the graph schema: contractor, skill, project, client, incident
- [x] Implement ingestion
  - Chunk, embed with `bge-m3` and load text into Chroma, using cosine distance
  - Load entities and relationships into Neo4j, received as structured JSON alongside the source
- [x] Implement CRUD for `/sources` (`POST`, `GET`, `PUT`, `DELETE`), synced across both databases by `source_id`
- [x] Add endpoints to modify graph nodes and relationships, used by the MCP Server
- [x] Expose `GET /graph` to return nodes and relationships as JSON
- [x] Write a seed script with sample data
  - Documents: policies, contracts and safety manuals
  - Graph: contractors, skills, projects and clients consistent with those documents

**Done when:** creating, updating or deleting a source is reflected in both databases.

## T3. Build the informational subgraph

**Detailed plan:** [t3-informational-subgraph.md](./t3-informational-subgraph.md)

**Depends on:** T2

- [x] Implement the Chroma retriever
- [x] Implement read-only Neo4j queries
- [x] Build the LangGraph flow: run RAG and KG in parallel, then synthesize an answer with sources
- [x] Pass the evaluation with the real Qwen

**Done when:** it answers a question that needs data from both.

## T4. Build the MCP Server (`:8002`)

**Detailed plan:** [t4-mcp-server.md](./t4-mcp-server.md)

**Depends on:** T2

- [x] Set up the FastMCP server over HTTP
- [x] Implement the action tools
  - `assign_contractor`: assign a contractor to a project
  - `update_project_status`: change the status of a project
  - `report_incident`: record an incident
- [x] Define typed schemas, validation and clear errors
- [x] Route all writes through the Knowledge API

**Done when:** the tools work from MCP Inspector, without the agent.

## T5. Build the main agent (`:2024`)

**Depends on:** T3, T4

- [ ] Expose the informational subgraph as a single tool
- [ ] Discover MCP tools dynamically
- [ ] Delegate routing to LLM tool calling, with no manual routing
- [ ] Support mixed requests, such as "assign the best available electrician": query first, then act
- [ ] Add conversation memory, limited to the model's context size
- [ ] Show a clear message when the Ollama server is unavailable or times out
- [ ] Serve the HTTP API with `langgraph dev`

**Done when:** it informs, acts or does both as requested, and uses a new MCP tool without changes to its code.

## T6. Connect the chat UI (`:3000`)

**Depends on:** T5

- [ ] Configure Agent Chat UI to use the agent, with no custom frontend

**Done when:** users can ask questions and run actions from the chat.

## T7. Test and document the solution

**Depends on:** T6

- [ ] Write integration tests for the Knowledge API and MCP Server
- [ ] Evaluate the agent on questions, actions and mixed requests
- [ ] Verify that an action is reflected in the next informational query
- [ ] Test extensibility by adding a new MCP tool
- [ ] Write the setup guide, architecture diagram and usage examples

**Done when:** someone else can run it by following the guide, and every README criterion has a test.

## Optional

- [ ] Build a visual page for the KG (Neo4j Browser at `:7474` covers this meanwhile)
- [ ] Extract entities automatically with an LLM
- [ ] Expose the solution as an MCP Server for VS Code or Copilot

## README criteria coverage

| Criterion | Tasks |
|---|---|
| Informational queries go through a centralized RAG + KG agent flow | T3, T5 |
| Actions are always executed through an MCP Server | T4, T5 |
| The agent selects the route autonomously | T5 |
| No manual conditional logic | T5 |
| Modular and extensible; tools can be added without modifying routing logic | T5, T7 |
| The MCP Server handles all actions and uses correct MCP schemas | T4 |
| Existing, passive chat UI | T6 |
