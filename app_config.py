"""Application configuration loading and validation."""

import json
from pathlib import Path

from pydantic import AnyHttpUrl, BaseModel


class AppConfig(BaseModel):
    """Application settings loaded from config.json at startup."""

    api_url: AnyHttpUrl
    system_prompt_path: str


def load_config(config_path: Path | None = None) -> AppConfig:
    """Load and validate application settings from the JSON config file."""
    path = config_path or Path(__file__).with_name("config.json")
    with path.open(encoding="utf-8") as config_file:
        return AppConfig.model_validate(json.load(config_file))
