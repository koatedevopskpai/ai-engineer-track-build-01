"""Deterministic test doubles for the LLM and the retriever (no network, no Ollama)."""
from __future__ import annotations

from types import SimpleNamespace

USAGE = {"input_tokens": 100, "output_tokens": 20}
PASSWORD_CONTEXT = (
    "Users reset a forgotten password via the self-service portal at /account/reset."
)


class FakeLLM:
    """Answers triage and drafting prompts with scripted text; records prompts."""

    def __init__(self, tier: str = "L1", draft: str | None = None, usage: dict | None = None):
        self.tier = tier
        self.draft = PASSWORD_CONTEXT if draft is None else draft
        self.usage = USAGE if usage is None else usage
        self.prompts: list[str] = []
        self.calls = 0

    def invoke(self, prompt: str):
        self.prompts.append(prompt)
        self.calls += 1
        if "Return only one of L1/L2/L3" in prompt:
            return SimpleNamespace(content=self.tier, usage_metadata=self.usage)
        return SimpleNamespace(content=self.draft, usage_metadata=self.usage)


class FakeRetriever:
    """Callable retriever returning fixed documents and recording queries."""

    def __init__(self, docs: list[str] | None = None):
        self.docs = [PASSWORD_CONTEXT] if docs is None else list(docs)
        self.queries: list[str] = []

    def __call__(self, query: str, k: int = 3) -> list[str]:
        self.queries.append(query)
        return self.docs[:k]
