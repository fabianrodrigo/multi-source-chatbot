from datetime import date
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[4] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    knowledge_api_url: str = Field(default="http://localhost:8001", min_length=1)
    current_date: date | None = Field(
        default=None, description="Replaces today's date, so tests always expect the same"
    )

    def today(self) -> date:
        return self.current_date or date.today()
