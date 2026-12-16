import httpx
from langchain_core.messages import BaseMessage
from langchain_ollama import ChatOllama
from pydantic import BaseModel, ValidationError

from agent.config import Settings
from agent.errors import DependencyError, IncompleteReplyError

TIMEOUT = 300
# Without a limit, the model can repeat itself forever. Normal replies use less than half.
MAX_REPLY_TOKENS = 2000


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

    def ask[Reply: BaseModel](self, messages: list[BaseMessage], reply_type: type[Reply]) -> Reply:
        """Return the reply in the format of a Pydantic model."""
        try:
            reply = self._model.invoke(messages, format=reply_type.model_json_schema()).text
        except (ConnectionError, httpx.TransportError) as error:
            raise DependencyError(f"Ollama is unavailable ({type(error).__name__})") from error
        try:
            return reply_type.model_validate_json(reply)
        except ValidationError as error:
            # The format is guaranteed unless the length limit cuts the reply.
            raise IncompleteReplyError("The model's reply was too long") from error
