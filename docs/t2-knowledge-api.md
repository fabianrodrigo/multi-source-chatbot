# T2: Knowledge API

Analysis and implementation plan for T2 in [tasks.md](./tasks.md).

**Status:** implemented. All tests pass with an imitated Ollama; the run against the real Ollama server is pending.

## Goal

Build the service that owns all the data: it stores each source in Chroma (text) and Neo4j (facts), and keeps both in sync. It is the only component that writes to the databases.

| Who | Uses it to |
|---|---|
| Administrator and seed script | Manage sources |
| MCP Server (T4) | Execute actions, such as assigning a contractor |
| Informational subgraph (T3) | Nothing: it reads Chroma and Neo4j directly |

## What is a source

A document plus the structured facts it contains:

```json
{
  "title": "Riverside Tower contract",
  "text": "# Riverside Tower\n\nAll electrical work requires...",
  "nodes": [
    {"type": "Project", "name": "Riverside Tower", "properties": {"status": "active"}},
    {"type": "Skill", "name": "Electrical"}
  ],
  "relationships": [
    {
      "type": "REQUIRES_SKILL",
      "from": {"type": "Project", "name": "Riverside Tower"},
      "to": {"type": "Skill", "name": "Electrical"}
    }
  ]
}
```

- The text is Markdown or plain text. PDF and Word files are out of scope.
- Facts are written by hand, not extracted by an LLM, so they are predictable. Automatic extraction is optional in `tasks.md`.
- `nodes` and `relationships` may be empty, for example in a general policy.

## Graph schema

Contractors, skills, projects, clients and incidents are the **nodes** of the graph. **Relationships** connect them.

```
(Contractor)-[:HAS_SKILL]->(Skill)<-[:REQUIRES_SKILL]-(Project)-[:BELONGS_TO]->(Client)
(Contractor)-[:ASSIGNED_TO]->(Project)<-[:AFFECTS]-(Incident)
```

| Node | Properties besides `name` |
|---|---|
| Contractor | `available`, `hourly_rate`, `certified_until` |
| Skill | none |
| Project | `status` (`planned`, `active`, `on_hold`, `completed`), `location`, `start_date` |
| Client | `industry` |
| Incident | `description`, `severity` (`low`, `medium`, `high`), `reported_at` |

- `Incident` is needed by the `report_incident` action in T4.
- Each node is identified by its type and normalized name, so "Maria Lopez" and "maria lopez" are the same contractor. Two contractors with the same name are not supported.
- Only these types and properties are accepted. Anything else returns a validation error.

## Who owns each fact

A fact can come from several sources, or from an action. Deleting a document must not delete facts that something else still supports.

Each node and relationship keeps a list of its origins: source IDs, or `action` when the MCP Server wrote it.

| Event | Result |
|---|---|
| A source is created | Its ID is added to its facts |
| A source is deleted | Its ID is removed, and facts without any origin left are deleted |
| A source is updated | Facts that are no longer in it are treated as deleted from it |
| An action assigns a contractor | `action` is added to the relationship and both nodes, so they survive source changes |

`Project.status` and `Contractor.available` change during daily operation. A source only sets them when they have no value yet; after that, only the node endpoints change them. Otherwise, reloading a document would undo an action.

Two limits of this design:

- Reloading a document creates again the nodes and relationships it lists, even if an action deleted them.
- A property removed from a document keeps its last value until it is changed or set to null.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/sources` | Create a source with a generated ID |
| `GET` | `/sources` | List sources, without their text |
| `GET` | `/sources/{id}` | Get a full source |
| `PUT` | `/sources/{id}` | Create or replace a source with a known ID |
| `DELETE` | `/sources/{id}` | Delete a source |
| `PUT` | `/graph/nodes/{type}/{name}` | Create a node or update its properties |
| `DELETE` | `/graph/nodes/{type}/{name}` | Delete a node and its relationships |
| `PUT` | `/graph/relationships` | Create a relationship between existing nodes |
| `DELETE` | `/graph/relationships` | Delete a relationship |
| `GET` | `/graph` | Nodes and relationships as JSON, with a type filter and a limit |
| `GET` | `/health` | Status of Neo4j, Chroma and Ollama |

FastAPI also generates a page at `http://localhost:8001/docs` to try every endpoint from the browser.

The API has no authentication, so it listens on `127.0.0.1` only.

## Keeping both databases in sync

Neo4j and Chroma do not share transactions, so a failure can leave a source half saved. Neo4j stores the full source and its state, and is the reference.

**Create or update:**

1. Validate the request, split the text and compute the embeddings. If this fails, nothing is written.
2. Save the source and its facts in one Neo4j transaction, with state `pending`.
3. Save the new chunks in Chroma, then delete the old ones.
4. Change the state to `ready`.

**Delete:** set the state to `deleting`, delete the chunks from Chroma, then delete the source and its facts from Neo4j.

If a step fails, the API returns an error, and the state shows that the source is incomplete. Repeating the same `PUT` or `DELETE` finishes the work.

## Text ingestion

| Topic | Decision |
|---|---|
| Splitting | By Markdown structure and paragraphs, about 1,000 characters with an overlap of 150 |
| Embeddings | `bge-m3` on Ollama, with retries for dropped connections |
| Collection | One Chroma collection, `documents`, with cosine distance |
| Chunk metadata | `source_id`, `title` and position, so that answers can cite their sources |
| Model change | The collection stores the model name. The API refuses to mix vectors from different models. |

## Sample data

All fictional, in English, in `data/`:

- **Documents (about 6):** assignment policy, safety manual, certification policy, payment terms and two project contracts
- **Graph:** about 10 contractors, 8 skills, 6 projects and 4 clients, consistent with the documents
- **Questions that need both databases**, to test T3. For example, "Who can work at heights on Riverside Tower?" needs the safety manual and the contractors' skills.

`scripts/seed.py` loads everything through the API with fixed IDs, so running it again does not create duplicates.

## Project structure

```
├── services/knowledge-api/
│   ├── pyproject.toml
│   ├── src/knowledge_api/
│   │   ├── main.py               # creates the application and registers the endpoints
│   │   ├── config.py             # settings from the root .env
│   │   ├── routes/                   # HTTP endpoints
│   │   │   ├── source_routes.py
│   │   │   ├── node_routes.py        # contractors, skills, projects, clients, incidents
│   │   │   ├── relationship_routes.py
│   │   │   ├── graph_routes.py
│   │   │   └── health_routes.py
│   │   ├── models/                   # data types and validation
│   │   │   ├── graph_models.py       # node and relationship types
│   │   │   └── source_models.py      # source requests and responses
│   │   ├── services/                 # logic that combines both stores
│   │   │   └── source_service.py
│   │   └── stores/                   # database access
│   │       ├── graph_store.py        # Neo4j
│   │       └── vector_store.py       # splitting, embeddings and Chroma
│   └── tests/
│       ├── routes/                   # Playwright tests for every endpoint
│       └── services/                 # failures between both databases
├── data/                         # sample documents and facts
└── scripts/seed.py
```

Each folder has one responsibility:

| Folder | Does | Does not |
|---|---|---|
| `routes/` | Receives requests and returns responses and HTTP errors | Query the databases directly |
| `services/` | Keeps both databases in sync when a source changes | Know about HTTP |
| `stores/` | Reads and writes one database each | Know about the other database |
| `models/` | Defines the data and its validation | Depend on the other folders |

Calls go in one direction: `routes` → `services` → `stores`. Operations that only use Neo4j, such as nodes, relationships and the graph, go from `routes` to `stores`, because a service would add nothing.

## Implementation steps

- [x] 1. Create the service, its configuration and `/health`
- [x] 2. Define the graph types, constraints and node and relationship endpoints
- [x] 3. Implement text splitting, embeddings and Chroma storage
- [x] 4. Implement `/sources`, with fact ownership and synchronization
- [x] 5. Implement `GET /graph`
- [x] 6. Write the sample data and the seed script
- [x] 7. Document how to start and try the service in the README

Each step includes its tests.

## Verification

Playwright calls every endpoint of the running API. Tests use temporary Neo4j and Chroma containers, so they never touch development data. By default they imitate Ollama; `--ollama real` uses the server in `.env`.

1. Creating, updating and deleting a source is reflected in both databases.
2. Deleting a source keeps the facts supported by another source or by an action.
3. Updating a source does not revert a project status changed by an action.
4. If Chroma or Ollama fails midway, the source is reported as incomplete and repeating the request fixes it.
5. Unknown types, properties or nodes return a clear error.
6. With the real services, the seed script runs twice without duplicates, and a search in Chroma for "working at heights" returns the safety manual.

## Risks

| Risk | Mitigation |
|---|---|
| **Ollama drops connections.** It happened once while checking T1; the cause is unknown. | Retry, return a clear error, and write nothing until the embeddings are ready |
| **The databases get out of sync** | Source states and repeatable operations |
| **Cypher injection** | Types come from a fixed list, and values are always sent as parameters |
| **Other programs write to the databases directly** | By design, only this API writes. The subgraph in T3 uses read-only queries. |

## Approved decisions

1. **Facts are written by hand** in each source, instead of extracted by the LLM.
2. **Only Markdown and plain text**, without PDF or Word.
3. **Names identify nodes**, so two contractors cannot share a name.
4. **Actions win over documents** for project status and contractor availability.
