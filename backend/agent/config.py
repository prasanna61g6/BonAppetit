import os
from dataclasses import dataclass
from typing import Optional
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class LLMConfig:
    api_key: Optional[str]
    base_url: Optional[str]
    model: str
    temperature: float = 0.2
    provider: str = "openai-compatible"

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key and self.api_key.strip())


def get_llm_config() -> LLMConfig:
    groq_key = os.getenv("GROQ_API_KEY")
    llm_key = os.getenv("LLM_API_KEY")
    openai_key = os.getenv("OPENAI_API_KEY")

    api_key = llm_key or groq_key or openai_key
    base_url = os.getenv("LLM_BASE_URL") or os.getenv("OPENAI_BASE_URL")

    if not base_url and groq_key and not openai_key and not llm_key:
        base_url = "https://api.groq.com/openai/v1"
        provider = "groq"
    elif base_url and "groq" in base_url.lower():
        provider = "groq"
    elif openai_key and not base_url:
        provider = "openai"
    else:
        provider = "openai-compatible"

    default_model = "llama-3.3-70b-versatile" if provider == "groq" else "gpt-4o-mini"
    model = os.getenv("LLM_MODEL") or os.getenv("OPENAI_MODEL") or default_model

    temp_raw = os.getenv("LLM_TEMPERATURE", "0.2")
    try:
        temperature = float(temp_raw)
    except ValueError:
        temperature = 0.2

    return LLMConfig(
        api_key=api_key,
        base_url=base_url,
        model=model,
        temperature=temperature,
        provider=provider,
    )
