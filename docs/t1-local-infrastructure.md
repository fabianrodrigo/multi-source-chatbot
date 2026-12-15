# T1: Local Infrastructure

Analysis and implementation plan for T1 in [tasks.md](./tasks.md).

**Status:** implemented and verified on December 15, 2026. The fixed IP, firewall and sleep settings of the Ollama computer are still to be confirmed.

## Goal

Set up the foundation for every other task: the repo, the configuration, both databases, and proof that the self-hosted model is good enough for the agent.

Validating **tool calling** early is the priority. T5 depends on it, and the challenge does not allow replacing it with `if/else` routing.

## Decisions

| Topic | Decision |
|---|---|
| Use case | Contractor assignment assistant |
| LLM | `qwen3.8:27b` (18 GB) on Ollama, on another computer in the local network. Supports tool calling. |
| External AI providers | None. This avoids API rate limits and costs, and keeps the data in the local network. |
| Embeddings | `bge-m3` (about 1.2 GB) on the same Ollama server |
| Databases | Chroma (vectors) and Neo4j Community (knowledge graph), in Docker |
| Services | One folder per web service under `services/`, in a single repo managed as a `uv` workspace |
| Language | English for code, comments, docs, sample data and commits |
| Python | 3.12, managed with `uv`. The system Python is 3.9, which is too old. |

## Where everything runs

Everything runs on this Mac except Ollama.

| Component | Where | How | Port | Created in |
|---|---|---|---|---|
| Chroma | This Mac | Docker | 8000 | T1 |
| Neo4j | This Mac | Docker | 7687 (Bolt), 7474 (Browser) | T1 |
| Knowledge API | This Mac | Python process | 8001 | T2 |
| MCP Server | This Mac | Python process | 8002 | T4 |
| Agent | This Mac | `langgraph dev` | 2024 | T3, T5 |
| Chat UI | This Mac | Node process | 3000 | T6 |
| Ollama (Qwen 3.8 and `bge-m3`) | Other computer, local network | Ollama, reached by its IP | 11434 | External to the repo |

- **The databases run in Docker** because we use them as they are.
- **Our services run directly on the Mac** during development, so changes reload instantly and debugging is simpler. They can be added to `docker-compose` at the end.

```
This Mac                                        Other computer
┌──────────────────────────────────────┐        ┌──────────────────┐
│ Processes                            │        │ Ollama :11434    │
│   Chat UI        :3000               │  HTTP  │   Qwen 3.8       │
│   Agent          :2024 ──────────────┼───────►│   bge-m3         │
│   MCP Server     :8002               │        │                  │
│   Knowledge API  :8001 ──────────────┼───────►│                  │
│                                      │        └──────────────────┘
│ Docker                               │
│   Chroma         :8000               │
│   Neo4j          :7687, :7474        │
└──────────────────────────────────────┘
```

## Project structure

One folder per web service:

```
├── docker-compose.yml        # Chroma and Neo4j
├── .env.example              # shared configuration
├── .gitignore
├── .gitattributes            # LF line endings
├── .python-version
├── pyproject.toml            # uv workspace root
├── uv.lock
├── readme.md                 # original challenge + "Local setup" section
├── services/
│   ├── knowledge-api/        # T2: FastAPI, sources CRUD and graph
│   ├── mcp-server/           # T4: FastMCP, action tools only
│   └── agent/                # T3 and T5: main agent + informational subgraph
├── scripts/
│   └── check_infra.py        # T1
└── docs/
    ├── tasks.md
    ├── ollama.md             # Ollama server setup
    └── t1-local-infrastructure.md
```

- Each service has its own `pyproject.toml`, code and tests.
- Services never import each other's code.
- The MCP Server reaches the Knowledge API over HTTP, and the agent reaches the MCP Server over MCP. The informational subgraph reads Chroma and Neo4j directly.
- The informational subgraph lives inside `agent/` because it is part of the agent, not a separate web service.
- Actions live in `mcp-server/` and informational queries in `agent/`, which keeps the separation required by the challenge visible.

Each service folder is created in its own task. T1 only creates the root files and `scripts/`.

## Implementation steps

### 1. Initialize the git repo

- [x] Run `git init` on `main` and add `.gitignore`
- [x] Commit the existing documents
- [x] Add `.gitattributes` to enforce LF line endings

### 2. Create the Python workspace

- [x] Create the root `pyproject.toml` as a `uv` workspace, ready for `services/*`
- [x] Add the dependencies of `check_infra.py`: `pydantic-settings`, `langchain-ollama`, `ollama`, the Chroma client and `neo4j`
- [x] Add the development dependency: `ruff`

Each service declares its own dependencies in its own task.

### 3. Create `docker-compose.yml`

- [x] Define Chroma and Neo4j Community with pinned versions, named volumes and healthchecks
- [x] Publish ports on `127.0.0.1` only
- [x] Read the Neo4j password from `.env`

### 4. Add configuration

- [x] Create `.env.example`
- [x] Load typed settings in `check_infra.py`, with a clear error when a required variable is missing

All services share one root `.env`, but each one loads only the variables it needs.

| Variable | Initial value |
|---|---|
| `LLM_BASE_URL` | `http://<ollama-host-ip>:11434` |
| `LLM_MODEL` | `qwen3.8:27b` |
| `LLM_CONTEXT_TOKENS` | `32768`, adjusted after measuring memory |
| `EMBEDDINGS_BASE_URL` | `http://<ollama-host-ip>:11434` |
| `EMBEDDINGS_MODEL` | `bge-m3` |
| `CHROMA_HOST` | `localhost` |
| `CHROMA_PORT` | `8000` |
| `NEO4J_URI` | `bolt://localhost:7687` |
| `NEO4J_USER` | `neo4j` |
| `NEO4J_PASSWORD` | set locally, never committed |

### 5. Write `scripts/check_infra.py`

The script reports OK or FAIL for each check and exits with an error if any fails.

- [x] Check that Chroma and Neo4j respond
- [x] Check that Ollama responds and has both models
- [x] Check that embeddings return vectors of a constant dimension
- [x] Check tool calling with two dummy tools, using 5 different prompts per case
- [x] Compare results with and without thinking, which Qwen 3.8 enables by default
- [x] Report success rate and latency

| Tool calling case | Expected result |
|---|---|
| Question | Calls the informational tool |
| Action request | Calls the action tool with the correct arguments |
| Greeting | Calls no tool |

The check passes when at least one mode, with or without thinking, gets 15 out of 15. The agent will use the fastest mode that passes.

### 6. Document the setup

- [x] Add requirements, Ollama setup, database startup and verification to the README
- [x] Mark the verified T1 items in `tasks.md`

## Prerequisites

**On the Ollama computer**, following [ollama.md](./ollama.md):

- [ ] Update Ollama to its latest version
- [x] Confirm that `ollama list` shows `qwen3.8:27b`
- [x] Run `ollama pull bge-m3`
- [x] Confirm that `ollama show qwen3.8:27b` lists `tools` under Capabilities
- [x] Set `OLLAMA_HOST=0.0.0.0` and restart Ollama
- [ ] Allow port 11434 in the firewall for the local network only
- [ ] Reserve a fixed IP in the router
- [ ] Disable automatic sleep while the chatbot is in use
- [x] Check with `ollama ps` that the models fit in GPU memory

Ollama has no authentication by default, so port 11434 must not be forwarded to the internet.

**On this Mac:**

- [x] Start Docker Desktop

Without access to the Ollama computer, only the databases can be verified.

## Verification

1. `docker compose up -d --wait` leaves both services healthy.
2. A test record saved in each database survives `docker compose down` followed by `up`. The records are then deleted.
3. `uv run python scripts/check_infra.py` passes against the Ollama computer.
4. With a wrong Ollama URL, the script fails with a clear message.
5. With a missing required variable, the script names it and exits with an error.
6. `uv run ruff check` passes.
7. `git status` does not list `.env`.

## Preliminary model test

Run on December 15, 2026 from this Mac against the real server (Ollama 0.40.22, MLX runner, 32k context), with two dummy tools and one run per prompt:

| Mode | Correct | Average | Slowest |
|---|---|---|---|
| Without thinking | 15/15 | 2.3 s | 7.5 s |
| With thinking | 15/15 | 4.9 s | 15.2 s |

The agent will start without thinking, since it is faster and equally accurate here. Mixed and multi-turn requests were not tested; T5 covers them.

## Memory on the Ollama computer

| Item | Approximate size |
|---|---|
| `qwen3.8:27b` | 18 GB, according to the [Ollama library](https://ollama.com/library/qwen3.8/tags) |
| `bge-m3` | 1.2 GB |
| Context | Grows with `LLM_CONTEXT_TOKENS`; measure it with `ollama ps` |

Both models need about 19 GB before counting the context, so the computer needs at least 24 GB of GPU or unified memory, and preferably 32 GB. With less, part of the model would run on the CPU and be much slower.

Ollama chooses a [default context size](https://docs.ollama.com/context-length) based on memory, and it can be as low as 4k tokens. We always set it explicitly, because a short context can silently cut off instructions or tool definitions.

## Risks

| Risk | Mitigation |
|---|---|
| **The model chooses the wrong tool** or invents arguments. | Run the tool calling check before T2. Adjust tool descriptions, context and thinking. If it still fails, choose another model. |
| **Slow responses.** A mixed request makes several model calls. | Measure latency in the check, and disable thinking if it does not improve accuracy. |
| **The models do not fit in memory.** | Reduce the context or use a smaller model. |
| **The Ollama computer is off, asleep or changes its IP.** | Reserve its IP, disable sleep, and use timeouts and clear errors. |
| **Evaluators cannot reach the local network.** | Keep the URL and models configurable in `.env`, so they can use their own Ollama. Record a demo. |
| **The embeddings model changes.** Vectors from different models are incompatible. | Re-embed all documents after changing it. |
