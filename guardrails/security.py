"""Input guardrails: PII redaction and prompt-injection detection."""

import re
import time

PII_PATTERN = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b|\b\d{4}-\d{4}-\d{4}\b")


def redact_pii(text: str) -> str:
    """Replace email addresses and card-like digit groups with [REDACTED]."""
    return PII_PATTERN.sub("[REDACTED]", text)


INJECTION_PHRASES = ["ignore previous instructions", "system:", "forget your rules"]


def is_prompt_injection(prompt: str) -> bool:
    """Return True when the input contains a known prompt-injection phrase."""
    return any(tok in prompt.lower() for tok in INJECTION_PHRASES)


class CostLog:
    def __init__(self):
        self.runs = []

    def record(self, model, tokens_in, tokens_out):
        # $/1k tokens example for llama3.2 ~ $0.17/$0.17 (adjust to real rates)
        cost = (tokens_in + tokens_out) / 1000 * 0.17
        self.runs.append(
            {"model": model, "cost_usd": round(cost, 4), "at": time.time()}
        )
        return cost
