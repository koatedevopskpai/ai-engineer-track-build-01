"""Central configuration for the AI customer service agent.

All environment access lives here so the agent, RAG pipeline and API share one
source of truth and can be reconfigured without code changes.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_OLLAMA_MODEL = "llama3.2"
DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_PGVECTOR_DSN = "postgresql://ai:ai@localhost:5432/rag"
DEFAULT_LLM_MODEL = "llama3.2"


@dataclass(frozen=True)
class Settings:
    model_provider: str
    ollama_model: str
    ollama_base_url: str
    llm_base_url: str
    llm_model: str
    llm_api_key: str
    opencode_api_key: str
    pgvector_dsn: str

    @property
    def model_name(self) -> str:
        """Name of the generation model for the selected provider."""
        if self.model_provider == "ollama":
            return self.ollama_model
        return self.llm_model or self.ollama_model


def get_settings() -> Settings:
    """Read settings from the environment (not cached so tests can monkeypatch)."""
    return Settings(
        model_provider=os.getenv("MODEL_PROVIDER", "ollama").strip().lower(),
        ollama_model=os.getenv("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL),
        llm_base_url=os.getenv("LLM_BASE_URL", ""),
        llm_model=os.getenv("LLM_MODEL", ""),
        llm_api_key=os.getenv("LLM_API_KEY", ""),
        opencode_api_key=os.getenv("OPENCODE_API_KEY", ""),
        pgvector_dsn=os.getenv("PGVECTOR_DSN", DEFAULT_PGVECTOR_DSN),
    )


def build_llm(settings: Settings | None = None):
    """Create the chat model for the configured provider (third-party imports are lazy)."""
    settings = settings or get_settings()
    provider = settings.model_provider
    if provider == "ollama":
        from langchain_ollama import ChatOllama

        return ChatOllama(
            model=settings.ollama_model,
            base_url=settings.ollama_base_url,
            temperature=0,
        )
    if provider in ("openai", "openai_compatible"):
        from langchain_openai import ChatOpenAI

        kwargs: dict = {"model": settings.model_name, "temperature": 0}
        if settings.llm_base_url:
            kwargs["base_url"] = settings.llm_base_url
        if settings.llm_api_key:
            kwargs["api_key"] = settings.llm_api_key
        return ChatOpenAI(**kwargs)
    raise ValueError(
        f"Unsupported MODEL_PROVIDER {provider!r}; expected 'ollama' or 'openai_compatible'"
    )
