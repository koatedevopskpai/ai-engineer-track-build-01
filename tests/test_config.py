import sys

import pytest

import config

ENV_VARS = [
    "MODEL_PROVIDER",
    "OLLAMA_MODEL",
    "OLLAMA_BASE_URL",
    "LLM_BASE_URL",
    "LLM_MODEL",
    "LLM_API_KEY",
    "OPENCODE_API_KEY",
    "PGVECTOR_DSN",
]


def _clear(monkeypatch):
    for var in ENV_VARS:
        monkeypatch.delenv(var, raising=False)


def test_defaults(monkeypatch):
    _clear(monkeypatch)
    settings = config.get_settings()
    assert settings.model_provider == "ollama"
    assert settings.ollama_model == "llama3.2"
    assert settings.model_name == "llama3.2"
    assert settings.pgvector_dsn.endswith(":5432/rag")


def test_environment_overrides(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("MODEL_PROVIDER", " OpenAI_Compatible ")
    monkeypatch.setenv("LLM_BASE_URL", "https://example-llm.test/v1")
    monkeypatch.setenv("LLM_MODEL", "provider-model")
    monkeypatch.setenv("PGVECTOR_DSN", "postgresql://u:p@db:5432/x")
    settings = config.get_settings()
    assert settings.model_provider == "openai_compatible"
    assert settings.model_name == "provider-model"
    assert settings.llm_base_url == "https://example-llm.test/v1"
    assert settings.pgvector_dsn == "postgresql://u:p@db:5432/x"


def test_model_name_falls_back_to_ollama_model_for_cloud_provider():
    settings = config.Settings(
        model_provider="openai_compatible",
        ollama_model="llama3.2",
        ollama_base_url="http://localhost:11434",
        llm_base_url="",
        llm_model="",
        llm_api_key="",
        opencode_api_key="",
        pgvector_dsn="",
    )
    assert settings.model_name == "llama3.2"


def test_build_llm_rejects_unknown_provider(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("MODEL_PROVIDER", "mystery")
    with pytest.raises(ValueError, match="Unsupported MODEL_PROVIDER"):
        config.build_llm()


def test_build_llm_ollama_branch(monkeypatch):
    captured = {}

    class FakeChatOllama:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    fake_module = type("M", (), {"ChatOllama": FakeChatOllama})
    monkeypatch.setitem(sys.modules, "langchain_ollama", fake_module)
    _clear(monkeypatch)
    config.build_llm()
    assert captured == {"model": "llama3.2", "base_url": "http://localhost:11434", "temperature": 0}


def test_build_llm_openai_compatible_branch(monkeypatch):
    captured = {}

    class FakeChatOpenAI:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    fake_module = type("M", (), {"ChatOpenAI": FakeChatOpenAI})
    monkeypatch.setitem(sys.modules, "langchain_openai", fake_module)
    _clear(monkeypatch)
    monkeypatch.setenv("MODEL_PROVIDER", "openai_compatible")
    monkeypatch.setenv("LLM_MODEL", "provider-model")
    monkeypatch.setenv("LLM_BASE_URL", "https://llm.example.test/v1")
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    config.build_llm()
    assert captured == {
        "model": "provider-model",
        "temperature": 0,
        "base_url": "https://llm.example.test/v1",
        "api_key": "test-key",
    }
