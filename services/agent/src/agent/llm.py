from typing import Any

import httpx
from langchain_core.messages import BaseMessage
from langchain_ollama import ChatOllama

from agent.config import Settings
from agent.errors import DependencyError

TIMEOUT = 300
# Without a limit, the model can repeat itself forever. Normal replies use less than half.
MAX_REPLY_TOKENS = 1000


class LanguageModel:
    def __init__(self, settings: Settings) -> None:
        self._model = ChatOllama(
            base_url=settings.llm_base_url,
            model=settings.llm_model,
            num_ctx=settings.llm_context_tokens,
            num_predict=MAX_REPLY_TOKENS,
            temperature=0,
            # The checks in T1 were just as accurate without thinking, and twice as fast.
            reasoning=False,
            client_kwargs={"timeout": TIMEOUT},
        )

    def ask(self, messages: list[BaseMessage], schema: dict[str, Any] | None = None) -> str:
        """Return the reply, which is JSON if a JSON schema is given."""
        options = {"format": schema} if schema else {}
        try:
            return self._model.invoke(messages, **options).text
        except (ConnectionError, httpx.TransportError) as error:
            raise DependencyError(f"Ollama is unavailable ({type(error).__name__})") from error
