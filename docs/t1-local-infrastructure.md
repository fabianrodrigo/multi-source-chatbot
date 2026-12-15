# T1: Local Infrastructure

Analysis and implementation plan for T1 in [tasks.md](./tasks.md).

**Status:** planned, not started.

## Goal

Set up the foundation for every other task: the repo, the configuration, both databases, and proof that the self-hosted model is good enough for the agent.

Validating **tool calling** early is the priority. T5 depends on it, and the challenge does not allow replacing it with `if/else` routing.

## Decisions

| Topic | Decision |
|---|---|
| Use case | Contractor assignment assistant |
| LLM | Qwen 3.6 (about 16 GB) on Ollama, on another computer in the local network with 32 GB of memory. No external AI providers. |
| Embeddings | `bge-m3` (about 1.2 GB) on the same Ollama server |
| Databases | Chroma (vectors) and Neo4j Community (knowledge graph), in Docker |
| Language | English for code, comments, docs, sample data and commits |
| Python | 3.12, managed with `uv`. The system Python is 3.9, which is too old. |

## Target setup

```
This Mac                                  Other computer (local network)
├── Docker: Chroma 127.0.0.1:8000         └── Ollama :11434
├── Docker: Neo4j  127.0.0.1:7687, :7474      ├── Qwen 3.6
└── check_infra.py ─────────────────────────► └── bge-m3
```

## Project structure

```
├── docker-compose.yml
├── .env.example
├── .gitignore
├── .python-version
├── pyproject.toml
├── uv.lock
├── README.md                 # original challenge + "Local setup" section
├── tasks.md
├── docs/
│   └── t1-local-infrastructure.md
├── src/contractor_assistant/
│   ├── __init__.py
│   └── config.py             # typed settings, the only place that reads .env
├── scripts/
│   └── check_infra.py
└── tests/
    └── test_config.py
```

Folders for the Knowledge API, MCP Server and agent are created in their own tasks, to avoid empty folders.

## Implementation steps

### 1. Initialize the git repo

- [ ] Run `git init` on `main` and add `.gitignore` (`.env`, `.venv`, `.claude/worktrees/`)
- [ ] Commit the existing documents
- [ ] Continue on the `feat/t1-local-infrastructure` branch

### 2. Create the Python project

- [ ] Add runtime dependencies: `pydantic-settings`, `langchain-ollama`, the Chroma client and `neo4j`
- [ ] Add development dependencies: `pytest` and `ruff`

Only T1 dependencies are included. Each later task adds its own.

### 3. Create `docker-compose.yml`

- [ ] Define Chroma and Neo4j Community with pinned versions, named volumes and healthchecks
- [ ] Publish ports on `127.0.0.1` only
- [ ] Read the Neo4j password from `.env`

### 4. Add configuration

- [ ] Create `.env.example`
- [ ] Create `config.py`, with a clear error when a required variable is missing

| Variable | Initial value |
|---|---|
| `LLM_BASE_URL` | `http://<ollama-host-ip>:11434` |
| `LLM_MODEL` | exact name shown by `ollama list` |
| `LLM_CONTEXT_TOKENS` | `16384` |
| `EMBEDDINGS_BASE_URL` | `http://<ollama-host-ip>:11434` |
| `EMBEDDINGS_MODEL` | `bge-m3` |
| `CHROMA_HOST` | `localhost` |
| `CHROMA_PORT` | `8000` |
| `NEO4J_URI` | `bolt://localhost:7687` |
| `NEO4J_USER` | `neo4j` |
| `NEO4J_PASSWORD` | set locally, never committed |

### 5. Write `scripts/check_infra.py`

The script reports OK or FAIL for each check and exits with an error if any fails.

- [ ] Check that Chroma and Neo4j respond
- [ ] Check that Ollama responds and has both models
- [ ] Check that embeddings return vectors of a constant dimension
- [ ] Check tool calling with two dummy tools, running each case 5 times
- [ ] Report success rate and latency

| Tool calling case | Expected result |
|---|---|
| Question | Calls the informational tool |
| Action request | Calls the action tool with the correct arguments |
| Greeting | Calls no tool |

The tool calling check passes only with 15 out of 15.

### 6. Document the setup

- [ ] Add requirements, Ollama setup, database startup and verification to the README
- [ ] Mark the verified T1 items in `tasks.md`

## Prerequisites

**On the Ollama computer:**

- [ ] Run `ollama pull bge-m3`
- [ ] Get the exact LLM name with `ollama list`
- [ ] Confirm that `ollama show <model>` lists `tools` under Capabilities
- [ ] Set `OLLAMA_HOST=0.0.0.0` and restart Ollama
- [ ] Allow port 11434 in the firewall for the local network only
- [ ] Reserve a fixed IP in the router

Ollama has no authentication by default, so port 11434 must not be forwarded to the internet.

**On this Mac:**

- [ ] Start Docker Desktop

The files can be written without these prerequisites, but the databases and the model cannot be verified.

## Verification

1. `docker compose up -d --wait` leaves both services healthy.
2. A test record saved in each database survives `docker compose down` followed by `up`. The records are then deleted.
3. `uv run python scripts/check_infra.py` passes against the Ollama computer.
4. With a wrong Ollama URL, the script fails with a clear message.
5. `uv run pytest` and `uv run ruff check` pass.
6. `git status` does not list `.env`.

## Main risk

Qwen 3.6 may not reach 15 out of 15 in the tool calling check. If so:

1. Adjust the tool descriptions, context size and reasoning mode.
2. If it still fails, review the results and choose another model before starting T2.
