import httpx
from langchain_core.messages import BaseMessage
from langchain_ollama import ChatOllama

from agent.config import Settings
from agent.errors import DependencyError

TIMEOUT = 300


class LanguageModel:
    def __init__(self, settings: Settings) -> None:
        self._model = ChatOllama(
            base_url=settings.llm_base_url,
            model=settings.llm_model,
            num_ctx=settings.llm_context_tokens,
            temperature=0,
            # The checks in T1 were just as accurate without thinking, and twice as fast.
            reasoning=False,
            client_kwargs={"timeout": TIMEOUT},
        )

    def ask(self, messages: list[BaseMessage]) -> str:
        try:
            return self._model.invoke(messages).text
        except (ConnectionError, httpx.TransportError) as error:
            raise DependencyError(f"Ollama is unavailable ({type(error).__name__})") from error
