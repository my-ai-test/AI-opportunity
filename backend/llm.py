from __future__ import annotations

import json
import logging
import re
from typing import Any
import httpx

logger = logging.getLogger(__name__)


def extract_json_payload(text: str) -> dict[str, Any] | list[Any]:
    """Robustly extract JSON object or array from an LLM completion response."""
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start_obj = cleaned.find("{")
        end_obj = cleaned.rfind("}")
        if start_obj != -1 and end_obj != -1 and end_obj > start_obj:
            return json.loads(cleaned[start_obj : end_obj + 1])
        raise


class LLMClient:
    """OpenAI-compatible async LLM client supporting DeepSeek, OpenAI, Gemini, Qwen, OpenRouter."""

    def __init__(self, api_key: str, base_url: str, model: str, timeout: float = 75.0) -> None:
        self.api_key = (api_key or "").strip()
        self.base_url = (base_url or "https://api.deepseek.com/v1").rstrip("/")
        self.model = (model or "deepseek-chat").strip()
        self.timeout = timeout

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    async def complete_json(self, system_prompt: str, user_prompt: str, temperature: float = 0.35) -> dict[str, Any]:
        if not self.is_configured:
            raise RuntimeError("LLM_API_KEY is not configured")

        endpoint = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": self.model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {"type": "json_object"},
        }

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(endpoint, headers=headers, json=payload)
            if resp.status_code == 400 and "response_format" in resp.text:
                # Fallback for models that do not support response_format=json_object
                payload.pop("response_format", None)
                resp = await client.post(endpoint, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()

        content = data["choices"][0]["message"]["content"]
        parsed = extract_json_payload(content)
        if not isinstance(parsed, dict):
            raise ValueError("Expected JSON object from LLM completion")
        return parsed
