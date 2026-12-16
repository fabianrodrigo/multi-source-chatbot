from datetime import date
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[4] / ".env"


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
    current_date: date | None = Field(
        default=None, description="Replaces today's date, so evaluations always expect the same"
    )

    def today(self) -> date:
        return self.current_date or date.today()
