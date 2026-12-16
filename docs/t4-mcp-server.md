# T4: MCP Server

Analysis and implementation plan for T4 in [tasks.md](./tasks.md).

**Status:** implemented and verified on December 16, 2026.

## Goal

Build the service that executes actions. It is the only way for the agent to change data, and it never answers informational questions.

```
Main agent (T5) ──► MCP Server :8002 ──► Knowledge API :8001 ──► Neo4j
                    checks the rules     writes the change
```

The server does not call the LLM or connect to the databases, so actions work even when Ollama is off.

## Tools

| Tool | Parameters | Result |
|---|---|---|
| `assign_contractor` | `contractor`, `project` | The contractor is assigned to the project |
| `update_project_status` | `project`, `status`: `planned`, `active`, `on_hold` or `completed` | The project has the new status |
| `report_incident` | `project`, `description`, `severity`: `low`, `medium` or `high` | A new incident, linked to the project |

- Names ignore case, as in the Knowledge API. If a name does not exist, the error suggests the closest ones.
- Each tool returns what changed. Repeating an assignment or a status reports that nothing changed.
- The server generates the incident's name, such as `INC-20261216-1f3a9c`, and its date.

## Business rules

The rules are in the company's documents. The server also checks them before writing, because the model can make mistakes, as the T3 evaluation showed.

**`assign_contractor`** rejects the assignment, with every reason, unless:

| Rule | Source |
|---|---|
| The contractor is available | Assignment policy |
| The contractor has at least one skill that the project requires | Assignment policy |
| The certification is valid when the work starts, or today if it has already started | Both policies |
| The contractor would not exceed two active projects | Assignment policy |
| The work does not start today or in the next two days, which requires the operations manager's approval | Assignment policy |
| The project is not completed | Common sense: no document says it |

If a required fact is missing, such as the certification date, the assignment is also rejected.

Choosing the cheapest candidate is a preference, not a condition. The agent applies it when it recommends someone, and the server does not enforce it.

**`report_incident`** with high severity also puts a planned or active project on hold, as the safety manual requires. The result says so.

**`update_project_status`** accepts any change. If activating a project leaves someone with more than two active projects, the change is made and the result includes a warning.

**Cost of this decision:** the rules exist in two places. If a policy changes, its document and the server's code must both be updated.

## Errors

| Case | What the agent receives |
|---|---|
| Invalid parameter | The valid values |
| Unknown name | The closest names |
| Broken rule | Every reason, so it can explain them or propose someone else |
| Knowledge API unavailable | That the action could not be completed |
| Unexpected error | A generic message. The details stay in the server's log. |

These are MCP tool errors (`isError: true`), so the model can read them and react.

## Writing the changes

- The server reads the current facts with `GET /graph`, and writes with the node and relationship endpoints. The Knowledge API does not need changes.
- Names are always checked first, because the Knowledge API creates a node when it does not exist. Otherwise, a typo would create a new project.
- Actions run one at a time, so two simultaneous assignments cannot exceed the limit.
- An incident needs several writes. If one fails, the incident is deleted and the error is returned. If that also fails, the error includes the incident's name.
- Repeating an assignment or a status is safe. Repeating `report_incident` creates another incident, so the agent must not retry it automatically. The tools declare this with MCP annotations.

## Technical decisions

| Topic | Decision |
|---|---|
| Library | FastMCP 3.4. Version 4 uses `mcp` 2, which the current `langchain-mcp-adapters` does not support. |
| Transport | HTTP at `http://localhost:8002/mcp`, without sessions and with JSON responses, so it can also be tested with `curl` |
| Access | `127.0.0.1` only, without authentication. Requests from other websites are rejected. |

A throwaway server confirmed these versions work together: typed schemas, readable errors, and discovery from LangChain.

## Project structure

```
services/mcp-server/
├── pyproject.toml
├── src/mcp_server/
│   ├── main.py                   # creates the server and registers the tools
│   ├── config.py                 # settings from the root .env
│   ├── errors.py
│   ├── models.py                 # contractors and projects, and how to find them by name
│   ├── tools/                    # one file per tool: schema and steps
│   │   ├── assign_contractor.py
│   │   ├── update_project_status.py
│   │   ├── report_incident.py
│   │   └── parameters.py         # parameters shared by several tools
│   ├── rules/
│   │   └── assignment_rules.py   # the conditions, without HTTP or MCP
│   └── clients/
│       └── knowledge_api.py      # calls to the Knowledge API
└── tests/
```

Adding a tool means adding a file in `tools/` and registering it in `main.py`. The agent discovers it, without changes to its code.

`.env.example` gets one new variable, `KNOWLEDGE_API_URL`, with `http://localhost:8001` as its default value.

## How to try it

```bash
curl -s http://localhost:8002/mcp \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "assign_contractor", "arguments": {"contractor": "Emma Wilson", "project": "Harbor Bridge"}}}'
```

It can also be tried with MCP Inspector, from the browser with `npx @modelcontextprotocol/inspector`, or from the terminal:

```bash
npx @modelcontextprotocol/inspector --cli http://localhost:8002/mcp --transport http --method tools/list
```

## Implementation steps

- [x] 1. Create the service, its configuration and the Knowledge API client
- [x] 2. Implement the assignment rules and `assign_contractor`
- [x] 3. Implement `update_project_status`
- [x] 4. Implement `report_incident`
- [x] 5. Try the tools from MCP Inspector
- [x] 6. Document how to start and try the service in the README

Each step includes its tests.

## Verification

Playwright calls the MCP Server over HTTP. The server uses a real Knowledge API with temporary databases, and the date is fixed. The real Ollama is not needed.

1. The server lists exactly three tools, with their schemas, and none of them is informational.
2. Each action is visible in `GET /graph`, and survives reloading the sample data.
3. Each rule has a test that breaks only that rule, and checks that nothing was written.
4. A typo in a name creates nothing and suggests the right one.
5. A high severity incident puts the project on hold.
6. If the Knowledge API fails, the error is clear and no incident is left half saved.
7. LangChain discovers and calls the tools, as T5 will do.

| Example | Expected |
|---|---|
| Assign Emma Wilson to Harbor Bridge | Assigned |
| Assign David Chen to Lakeside Clinic | Rejected: his certification expired |
| Assign Ana Torres to Riverside Tower | Rejected: she is unavailable |
| Assign Omar Haddad to Riverside Tower | Rejected: he has none of the required skills |

## Risks

| Risk | Mitigation |
|---|---|
| **The model calls an action with the wrong person or project** | The server rejects what breaks a rule, but cannot detect a valid assignment that the user did not ask for. T5 decides whether to ask for confirmation. |
| **The rules in the code and the documents become different** | Each rule names its document, in the code and in this file |
| **An incident is reported twice** | The agent does not retry it automatically |
| **Someone else changes the data between the check and the write** | Accepted: the MCP Server is the only one that executes actions, and runs them one at a time |

## Out of scope

- Removing a contractor from a project. It is a good candidate for T7, which tests adding a new tool without changing the agent.
- Approvals by the operations manager and inspections by the safety manager. The server does not know who is asking.

## Approved decisions

1. **The server enforces the assignment rules**, instead of trusting the model.
2. **A high severity incident puts the project on hold** automatically.
3. **Assignments that start within two days are rejected**, because the approval cannot be verified.
4. **Three tools only**, leaving the removal of a contractor for T7.
