"""Answer generation with a hosted LLM. The API key stays in the backend."""

import json
import logging
from dataclasses import dataclass
from typing import Protocol

import httpx
from pydantic import SecretStr

logger = logging.getLogger("app")

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
# Room for the answer and the model's reasoning. Bangla needs many tokens.
MAX_OUTPUT_TOKENS = 2048
# Strict mode: the reply always has exactly this shape.
ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "found": {"type": "boolean"},
        "answer": {"type": "string"},
        # Asked for separately: the model often leaves markers out of short answers.
        "sources": {"type": "array", "items": {"type": "integer"}},
    },
    "required": ["found", "answer", "sources"],
    "additionalProperties": False,
}


@dataclass(frozen=True)
class Generated:
    found: bool  # false if the sources do not contain the answer
    answer: str
    sources: tuple[int, ...] = ()  # the source numbers the model says it used


class GenerationError(Exception):
    """A failure with a message that can be shown to the user."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


class Generator(Protocol):
    model: str

    def available(self) -> bool: ...
    def generate(self, instructions: str, prompt: str) -> Generated: ...


class GroqGenerator:
    """Never logs the key, the prompt or the response body."""

    def __init__(
        self,
        api_key: SecretStr | None,
        model: str,
        *,
        timeout: float = 30,
        transport: httpx.BaseTransport | None = None,  # for tests
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.transport = transport

    def available(self) -> bool:
        return self.api_key is not None

    def generate(self, instructions: str, prompt: str) -> Generated:
        if self.api_key is None:
            raise GenerationError(
                503,
                "llm_not_configured",
                "Chat needs a Groq API key. Set GROQ_API_KEY in .env and restart the backend.",
            )
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0,
            "max_completion_tokens": MAX_OUTPUT_TOKENS,
            "reasoning_effort": "low",
            "include_reasoning": False,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": ANSWER_SCHEMA},
            },
        }
        headers = {"Authorization": f"Bearer {self.api_key.get_secret_value()}"}
        try:
            with httpx.Client(timeout=self.timeout, transport=self.transport) as client:
                response = client.post(GROQ_URL, json=body, headers=headers)
        except httpx.HTTPError as error:
            logger.warning("llm request failed", extra={"error_type": type(error).__name__})
            raise GenerationError(
                503, "llm_unavailable", "Could not reach Groq. Check your internet connection."
            ) from None
        if response.status_code != 200:
            logger.warning("llm request rejected", extra={"status": response.status_code})
            raise _rejection(response)
        return _parse(response)


def _rejection(response: httpx.Response) -> GenerationError:
    status = response.status_code
    if status == 429:
        wait = response.headers.get("retry-after", "")
        when = f"in {wait} seconds" if wait.isdigit() else "later"
        message = f"Groq's free limit is used up for now. Try again {when}."
        return GenerationError(429, "llm_rate_limited", message)
    if status in (401, 403):
        return GenerationError(503, "llm_auth_failed", "Groq rejected the API key.")
    if status == 413:
        message = "The passages are too large for Groq's free limit. Try a shorter question."
        return GenerationError(503, "llm_request_too_large", message)
    return GenerationError(503, "llm_unavailable", f"Groq returned an error ({status}).")


def _parse(response: httpx.Response) -> Generated:
    try:
        choice = response.json()["choices"][0]
        if choice.get("finish_reason") == "length":
            raise ValueError("cut off")
        data = json.loads(choice["message"]["content"])
        sources = data["sources"]
        if not isinstance(data["found"], bool) or not isinstance(data["answer"], str):
            raise ValueError("wrong types")
        if not isinstance(sources, list) or not all(type(n) is int for n in sources):
            raise ValueError("wrong types")
    except (ValueError, KeyError, IndexError, TypeError) as error:
        logger.warning("llm reply unusable", extra={"error_type": type(error).__name__})
        raise GenerationError(
            502, "llm_bad_response", "The model's reply was incomplete. Please try again."
        ) from None
    return Generated(data["found"], data["answer"], tuple(sources))
