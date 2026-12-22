"""Configuration and provider selection for the manual AI check."""

from typing import Literal

import httpx
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.ai.base import AIProvider
from app.ai.groq import GroqProvider
from app.ai.mock import MockAIProvider
from app.core.config import BACKEND


class AISettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND / ".env", extra="ignore", hide_input_in_errors=True,
    )
    ai_provider: Literal["mock", "groq"] = "mock"
    groq_api_key: SecretStr = SecretStr("")
    gmail_local_extraction_enabled: bool = False


def create_provider(settings: AISettings, client: httpx.Client) -> AIProvider:
    if settings.ai_provider == "mock":
        return MockAIProvider()
    return GroqProvider(settings.groq_api_key, client)
