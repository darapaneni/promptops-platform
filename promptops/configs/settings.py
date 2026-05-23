"""
PromptOps Configuration
=======================
Central config loaded from environment variables with sensible defaults.
"""

import os
from dataclasses import dataclass, field


@dataclass
class Config:
    # Database
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///promptops.db")

    # OpenAI
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    DEFAULT_MODEL: str = os.getenv("DEFAULT_MODEL", "gpt-4o-mini")

    # HuggingFace
    HF_API_TOKEN: str = os.getenv("HF_API_TOKEN", "")
    HF_DEFAULT_MODEL: str = os.getenv("HF_DEFAULT_MODEL", "mistralai/Mistral-7B-Instruct-v0.2")

    # GitHub
    GITHUB_TOKEN: str = os.getenv("GITHUB_TOKEN", "")
    GITHUB_REPO: str = os.getenv("GITHUB_REPO", "")

    # App
    APP_NAME: str = "PromptOps Platform"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = os.getenv("DEBUG", "false").lower() == "true"
    SECRET_KEY: str = os.getenv("SECRET_KEY", "promptops-dev-secret-change-me")

    # Cost per 1K tokens (USD) – update as pricing changes
    COST_TABLE: dict = field(default_factory=lambda: {
        "gpt-4o":       {"input": 0.0025, "output": 0.0100},
        "gpt-4o-mini":  {"input": 0.00015, "output": 0.0006},
        "gpt-4":        {"input": 0.03, "output": 0.06},
        "gpt-3.5-turbo":{"input": 0.0005, "output": 0.0015},
    })

    def estimate_cost(self, model: str, input_tokens: int, output_tokens: int) -> float:
        rates = self.COST_TABLE.get(model, {"input": 0.001, "output": 0.002})
        return (input_tokens / 1000 * rates["input"]) + (output_tokens / 1000 * rates["output"])


config = Config()
