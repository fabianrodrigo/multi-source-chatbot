"""Check that the databases and the self-hosted models are ready to use.

Usage: uv run python scripts/check_infra.py
"""

import sys
import time
from collections.abc import Callable
from pathlib import Path

import chromadb
import ollama
from langchain_core.tools import tool
from langchain_ollama import ChatOllama, OllamaEmbeddings
from neo4j import GraphDatabase
from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
CONNECT_TIMEOUT = 10
# The first request can be slow while Ollama loads the model into memory.
MODEL_TIMEOUT = 300


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    llm_base_url: str = Field(min_length=1)
    llm_model: str = Field(min_length=1)
    llm_context_tokens: int = Field(default=32768, gt=0)
    embeddings_base_url: str = Field(min_length=1)
    embeddings_model: str = Field(min_length=1)
    chroma_host: str = "localhost"
    chroma_port: int = 8000
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = Field(min_length=1)


class CheckFailed(Exception):
    """A dependency responded, but not as required."""


# Dummy tools: they are offered to the model but never executed.
@tool
def search_knowledge(question: str) -> str:
    """Look up information about contractors, skills, projects, clients and company policies."""
    return ""


@tool
def assign_contractor(contractor_name: str, project_name: str) -> str:
    """Assign a contractor to a project. This changes company records."""
    return ""


SYSTEM_PROMPT = (
    "You are a contractor assignment assistant. Use the available tools to look up information "
    "or to perform actions the user requests. Reply directly when no tool is needed."
)

# (prompt, expected tool, expected arguments). None means no tool or no argument check.
TOOL_CASES: list[tuple[str, str | None, dict[str, str] | None]] = [
    ("Which contractors are certified electricians?", "search_knowledge", None),
    ("What does our safety policy say about working at heights?", "search_knowledge", None),
    ("Who is working on the Riverside Tower project?", "search_knowledge", None),
    ("How are contractors assigned to projects at our company?", "search_knowledge", None),
    ("Is Maria Lopez assigned to any project?", "search_knowledge", None),
    (
        "Assign Maria Lopez to the Riverside Tower project.",
        "assign_contractor",
        {"contractor_name": "Maria Lopez", "project_name": "Riverside Tower"},
    ),
    (
        "Please put John Smith on Harbor Bridge.",
        "assign_contractor",
        {"contractor_name": "John Smith", "project_name": "Harbor Bridge"},
    ),
    (
        "We need Ana Torres working on Central Mall, make it happen.",
        "assign_contractor",
        {"contractor_name": "Ana Torres", "project_name": "Central Mall"},
    ),
    (
        "Can you add David Chen to Hillside School?",
        "assign_contractor",
        {"contractor_name": "David Chen", "project_name": "Hillside School"},
    ),
    (
        "Lakeside Clinic should have Peter Novak on it. Go ahead and set that up.",
        "assign_contractor",
        {"contractor_name": "Peter Novak", "project_name": "Lakeside Clinic"},
    ),
    ("Hello!", None, None),
    ("Thanks, that was helpful.", None, None),
    ("Good morning, how are you?", None, None),
    ("What kind of things can you help me with?", None, None),
    ("Goodbye, have a nice day.", None, None),
]


def check_chroma(settings: Settings) -> str:
    client = chromadb.HttpClient(host=settings.chroma_host, port=settings.chroma_port)
    client.heartbeat()
    return "responding"


def check_neo4j(settings: Settings) -> str:
    auth = (settings.neo4j_user, settings.neo4j_password)
    with GraphDatabase.driver(
        settings.neo4j_uri, auth=auth, connection_timeout=CONNECT_TIMEOUT
    ) as driver:
        driver.verify_connectivity()
        return driver.get_server_info().agent


def require_model(base_url: str, model: str) -> ollama.Client:
    client = ollama.Client(host=base_url, timeout=CONNECT_TIMEOUT)
    try:
        installed = [item.model for item in client.list().models]
    except Exception as error:
        raise CheckFailed(f"cannot reach Ollama at {base_url} ({type(error).__name__})") from error
    if model not in installed and f"{model}:latest" not in installed:
        raise CheckFailed(f"'{model}' is not installed. Available: {', '.join(installed) or '-'}")
    return client


def check_llm_model(settings: Settings) -> str:
    client = require_model(settings.llm_base_url, settings.llm_model)
    if "tools" not in (client.show(settings.llm_model).capabilities or []):
        raise CheckFailed(f"'{settings.llm_model}' does not support tool calling")
    return f"{settings.llm_model} supports tools"


def check_embeddings(settings: Settings) -> str:
    require_model(settings.embeddings_base_url, settings.embeddings_model)
    embeddings = OllamaEmbeddings(
        base_url=settings.embeddings_base_url,
        model=settings.embeddings_model,
        client_kwargs={"timeout": MODEL_TIMEOUT},
    )
    vectors = embeddings.embed_documents(["Electrician", "A longer text about safety at heights."])
    sizes = {len(vector) for vector in vectors}
    if len(vectors) != 2 or len(sizes) != 1 or 0 in sizes:
        raise CheckFailed(f"unexpected vector sizes: {sorted(sizes)}")
    return f"{settings.embeddings_model}, {sizes.pop()} dimensions"


def tool_call_error(
    calls: list[dict], expected_tool: str | None, expected_args: dict[str, str] | None
) -> str | None:
    """Describe how the model's tool calls differ from the expected ones, if they do."""
    names = [call["name"] for call in calls]
    if names != ([expected_tool] if expected_tool else []):
        return f"expected {expected_tool or 'no tool'}, got {', '.join(names) or 'no tool'}"
    for name, value in (expected_args or {}).items():
        actual = str(calls[0]["args"].get(name, ""))
        if actual.strip().casefold() != value.casefold():
            return f"expected {name}='{value}', got '{actual}'"
    return None


def check_tool_calling_mode(settings: Settings, thinking: bool) -> tuple[bool, str]:
    model = ChatOllama(
        base_url=settings.llm_base_url,
        model=settings.llm_model,
        num_ctx=settings.llm_context_tokens,
        temperature=0,
        reasoning=thinking,
        client_kwargs={"timeout": MODEL_TIMEOUT},
    ).bind_tools([search_knowledge, assign_contractor])

    errors = []
    latencies = []
    total = len(TOOL_CASES)
    for number, (prompt, expected_tool, expected_args) in enumerate(TOOL_CASES, start=1):
        start = time.perf_counter()
        response = model.invoke([("system", SYSTEM_PROMPT), ("human", prompt)])
        latencies.append(time.perf_counter() - start)
        error = tool_call_error(response.tool_calls, expected_tool, expected_args)
        if error:
            errors.append(f"\n       - {prompt!r}: {error}")
        result = "wrong" if error else "ok"
        print(f"         {number}/{total} {result} {latencies[-1]:.1f}s  {prompt}", flush=True)

    summary = (
        f"{total - len(errors)}/{total} correct, "
        f"average {sum(latencies) / total:.1f}s, slowest {max(latencies):.1f}s"
    )
    return not errors, summary + "".join(errors)


def check_tool_calling(settings: Settings) -> str:
    """Compare both modes. One perfect mode is enough, because the agent can use that one."""
    passed = False
    lines = []
    for label, thinking in (("without thinking", False), ("with thinking", True)):
        print(f"[....] Tool calling {label}", flush=True)
        mode_passed, detail = check_tool_calling_mode(settings, thinking)
        passed = passed or mode_passed
        lines.append(f"\n       {label}: {detail}")
    if not passed:
        raise CheckFailed("no mode chose correctly in every case" + "".join(lines))
    return "at least one mode chose correctly in every case" + "".join(lines)


def run_check(name: str, check: Callable[[Settings], str], settings: Settings) -> bool:
    try:
        detail = check(settings)
    except Exception as error:  # Any failure must be reported without stopping the other checks.
        print(f"[FAIL] {name}: {error or type(error).__name__}", flush=True)
        return False
    print(f"[OK]   {name}: {detail}", flush=True)
    return True


def main() -> int:
    try:
        settings = Settings()
    except ValidationError as error:
        print(f"Invalid configuration. Check {ENV_FILE}:")
        for item in error.errors():
            print(f"  - {str(item['loc'][0]).upper()}: {item['msg']}")
        return 1

    results = [
        run_check("Chroma", check_chroma, settings),
        run_check("Neo4j", check_neo4j, settings),
        run_check("Embeddings", check_embeddings, settings),
    ]
    if run_check("LLM", check_llm_model, settings):
        results.append(run_check("Tool calling", check_tool_calling, settings))
    else:
        print("[SKIP] Tool calling: the LLM is not available")
        results.append(False)

    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
