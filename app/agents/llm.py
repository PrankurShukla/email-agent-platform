"""
LLM factory with tenacity retry logic and structured output helpers.
"""
import json
import time
from typing import Any, Optional, Type

import structlog
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, SystemMessage
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.config import get_settings

log = structlog.get_logger(__name__)
settings = get_settings()


def get_llm(temperature: Optional[float] = None) -> ChatGroq:
    """Return a configured ChatGroq instance."""
    return ChatGroq(
        model=settings.llm_model,
        temperature=temperature if temperature is not None else settings.llm_temperature,
        api_key=settings.groq_api_key,
        max_retries=settings.llm_max_retries,
    )


@retry(
    retry=retry_if_exception_type(Exception),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    reraise=True,
)
def call_llm_with_retry(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.1,
    agent_name: str = "unknown",
) -> str:
    """
    Call the LLM with automatic retries on failure.
    Returns the raw string response content.
    """
    llm = get_llm(temperature)
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_prompt),
    ]

    start = time.time()
    response = llm.invoke(messages)
    elapsed = time.time() - start

    log.info(
        "llm_call_success",
        agent=agent_name,
        model=settings.llm_model,
        elapsed_ms=round(elapsed * 1000),
        input_chars=len(system_prompt) + len(user_prompt),
        output_chars=len(response.content),
    )

    return response.content


def parse_json_response(raw: str) -> Any:
    """
    Safely parse a JSON string from LLM output.
    Strips markdown code fences if present.
    """
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        # Remove ```json ... ``` fences
        lines = cleaned.split("\n")
        cleaned = "\n".join(lines[1:-1]) if len(lines) > 2 else cleaned
    return json.loads(cleaned)