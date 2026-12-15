"""Prompt-cached hosted LLM client for Model A (extraction) and Model C (draft/revise)."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import time
from typing import Any, cast

import requests

LOGGER = logging.getLogger(__name__)

DEFAULT_NVIDIA_URL = "https://integrate.api.nvidia.com/v1"
DEFAULT_XKIRO_URL = "https://api.xkiro.com/v1"
DEFAULT_TIMEOUT_SECONDS = 90
DEFAULT_MAX_TOKENS = 1536
NVIDIA_MIN_MAX_TOKENS = 1024
HTTP_OK = 200
NS_PER_MS = 1_000_000.0


@dataclass(frozen=True)
class LLMCallResult:
    """Auditable response + token usage + cache status for a single prompt call."""

    model: str
    provider: str
    prompt_hash: str
    content: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cached: bool
    latency_ms: float


def _prompt_hash(provider: str, model: str, temperature: float, messages: list[dict[str, str]]) -> str:
    canonical = json.dumps(
        {
            "provider": provider,
            "model": model,
            "temperature": temperature,
            "messages": messages,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def extract_json_payload(raw_text: str) -> Any:
    """Parse JSON from raw LLM output, stripping optional markdown fences."""
    text = (raw_text or "").strip()
    if not text:
        raise ValueError("Empty LLM response")
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, flags=re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Locate outermost JSON object or array if surrounded by brief prose.
        obj_start = text.find("{")
        arr_start = text.find("[")
        starts = [idx for idx in (obj_start, arr_start) if idx >= 0]
        if not starts:
            raise
        start = min(starts)
        end_char = "}" if text[start] == "{" else "]"
        end = text.rfind(end_char)
        if end <= start:
            raise
        return json.loads(text[start : end + 1])


class CachedLLMClient:
    """Provider-pinned LLM caller that caches and logs every prompt+response to logs/prompts/*.json."""

    def __init__(self, cache_dir: Path, temperature: float = 0.0) -> None:
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.temperature = temperature
        self.call_stats: list[dict[str, Any]] = []

    def chat(
        self,
        *,
        provider: str,
        model: str,
        messages: list[dict[str, str]],
        max_tokens: int = DEFAULT_MAX_TOKENS,
        role_label: str = "unspecified",
    ) -> LLMCallResult:
        """Execute a deterministic prompt or replay its cached response."""
        key = _prompt_hash(provider, model, self.temperature, messages)
        cache_file = self.cache_dir / f"{key}.json"
        if cache_file.is_file():
            cached_data = json.loads(cache_file.read_text(encoding="utf-8"))
            usage = cached_data.get("usage") or {}
            res = LLMCallResult(
                model=str(cached_data["model"]),
                provider=str(cached_data["provider"]),
                prompt_hash=key,
                content=str(cached_data["response_text"]),
                prompt_tokens=int(usage.get("prompt_tokens", 0)),
                completion_tokens=int(usage.get("completion_tokens", 0)),
                total_tokens=int(usage.get("total_tokens", 0)),
                cached=True,
                latency_ms=0.0,
            )
            self.call_stats.append(
                {
                    "role": role_label,
                    "model": res.model,
                    "cached": True,
                    "prompt_tokens": res.prompt_tokens,
                    "completion_tokens": res.completion_tokens,
                    "total_tokens": res.total_tokens,
                    "latency_ms": 0.0,
                }
            )
            return res

        t0 = time.monotonic_ns()
        content, usage = self._dispatch(
            provider=provider,
            model=model,
            messages=messages,
            max_tokens=max_tokens,
        )
        latency_ms = (time.monotonic_ns() - t0) / NS_PER_MS

        if content:
            record = {
                "prompt_hash": key,
                "role": role_label,
                "provider": provider,
                "model": model,
                "temperature": self.temperature,
                "messages": messages,
                "response_text": content,
                "usage": usage,
                "latency_ms": round(latency_ms, 2),
            }
            cache_file.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")

        res = LLMCallResult(
            model=model,
            provider=provider,
            prompt_hash=key,
            content=content,
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
            total_tokens=int(usage.get("total_tokens", 0)),
            cached=False,
            latency_ms=round(latency_ms, 2),
        )
        self.call_stats.append(
            {
                "role": role_label,
                "model": res.model,
                "cached": False,
                "prompt_tokens": res.prompt_tokens,
                "completion_tokens": res.completion_tokens,
                "total_tokens": res.total_tokens,
                "latency_ms": res.latency_ms,
            }
        )
        return res

    def chat_json(
        self,
        *,
        provider: str,
        model: str,
        messages: list[dict[str, str]],
        max_tokens: int = DEFAULT_MAX_TOKENS,
        role_label: str = "unspecified",
    ) -> tuple[Any, LLMCallResult]:
        """Call LLM and parse JSON, performing at most one schema-repair retry on violation."""
        res = self.chat(
            provider=provider,
            model=model,
            messages=messages,
            max_tokens=max_tokens,
            role_label=role_label,
        )
        try:
            return extract_json_payload(res.content), res
        except (ValueError, json.JSONDecodeError) as first_err:
            LOGGER.warning("Invalid JSON from %s (%s); retrying once.", model, first_err)
            repair_messages = [
                *messages,
                {"role": "assistant", "content": res.content},
                {
                    "role": "user",
                    "content": (
                        "Your previous output was not valid JSON. Return ONLY valid JSON matching "
                        "the requested schema, with no commentary or markdown."
                    ),
                },
            ]
            res2 = self.chat(
                provider=provider,
                model=model,
                messages=repair_messages,
                max_tokens=max_tokens,
                role_label=f"{role_label}_retry",
            )
            return extract_json_payload(res2.content), res2

    def _dispatch(
        self,
        *,
        provider: str,
        model: str,
        messages: list[dict[str, str]],
        max_tokens: int,
    ) -> tuple[str, dict[str, int]]:
        if provider == "nvidia":
            base_url = os.environ.get("NVIDIA_BASE_URL", DEFAULT_NVIDIA_URL).rstrip("/")
            api_key = os.environ.get("NVIDIA_API_KEY", "").strip()
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Accept-Encoding": "identity",
            }
        elif provider == "xkiro":
            base_url = os.environ.get("XKIRO_BASE_URL", DEFAULT_XKIRO_URL).rstrip("/")
            api_key = os.environ.get("XKIRO_API_KEY", "").strip()
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            }
        else:
            raise ValueError(f"Unsupported LLM provider: {provider!r}")

        if not api_key:
            raise RuntimeError(f"API key missing for provider {provider!r}")

        effective_max_tokens = max(max_tokens, NVIDIA_MIN_MAX_TOKENS) if provider == "nvidia" else max_tokens
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": effective_max_tokens,
        }
        resp = requests.post(
            f"{base_url}/chat/completions",
            headers=headers,
            json=cast(Any, body),
            timeout=DEFAULT_TIMEOUT_SECONDS,
        )
        if resp.status_code != HTTP_OK:
            raise RuntimeError(
                f"LLM HTTP {resp.status_code} from {provider}/{model}: {resp.text[:200]}"
            )
        payload = resp.json()
        choice = (payload.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        content = str(msg.get("content") or "").strip()
        usage_raw = payload.get("usage") or {}
        usage = {
            "prompt_tokens": int(usage_raw.get("prompt_tokens", 0)),
            "completion_tokens": int(usage_raw.get("completion_tokens", 0)),
            "total_tokens": int(usage_raw.get("total_tokens", 0)),
        }
        return content, usage
