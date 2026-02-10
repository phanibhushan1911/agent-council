from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.config import Settings
from app.logging_config import get_logger

logger = get_logger("openrouter")


class OpenRouterError(Exception):
    """Base exception for OpenRouter API errors."""
    pass


class RateLimitError(OpenRouterError):
    """Raised when rate limited by OpenRouter (429)."""
    pass


class OpenRouterClient:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._client = httpx.AsyncClient(
            base_url=settings.openrouter_base_url.rstrip("/"),
            timeout=httpx.Timeout(settings.request_timeout_seconds),
        )

    async def close(self) -> None:
        await self._client.aclose()

    def _get_headers(self) -> dict[str, str]:
        """Get standard headers for API requests."""
        return {
            "Authorization": f"Bearer {self._settings.openrouter_api_key}",
            "HTTP-Referer": self._settings.openrouter_app_url,
            "X-Title": self._settings.openrouter_app_name,
        }

    @retry(
        retry=retry_if_exception_type(RateLimitError),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        before_sleep=lambda retry_state: logger.warning(
            "rate_limit_retry",
            attempt=retry_state.attempt_number,
            wait_time=retry_state.next_action.sleep if retry_state.next_action else 0,
        ),
    )
    async def chat_completion(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> str:
        headers = self._get_headers()
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        response = await self._client.post("/chat/completions", headers=headers, json=payload)
        
        if response.status_code == 429:
            logger.warning("rate_limited", model=model, status=429)
            raise RateLimitError(f"Rate limited: {response.text}")
        
        if response.status_code >= 400:
            logger.error("api_error", model=model, status=response.status_code, detail=response.text[:200])
            raise OpenRouterError(f"{response.status_code} {response.text}")
        
        data = response.json()
        return _extract_message_content(data)

    async def chat_completion_stream(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ):
        headers = self._get_headers()
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        async with self._client.stream("POST", "/chat/completions", headers=headers, json=payload) as response:
            if response.status_code == 429:
                logger.warning("rate_limited_stream", model=model, status=429)
                raise RateLimitError(f"Rate limited during stream")
            
            if response.status_code >= 400:
                text = await response.aread()
                logger.error("api_error_stream", model=model, status=response.status_code)
                raise OpenRouterError(f"{response.status_code} {text.decode(errors='replace')}")
            
            async for line in response.aiter_lines():
                if not line or not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if data_str == "[DONE]":
                    break
                
                delta_text, delta_type = _extract_delta_info(data_str)
                if delta_text:
                    yield delta_text, delta_type

    async def chat_completion_stream_with_tools(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        temperature: float,
        max_tokens: int,
    ):
        """
        Streaming chat completion with tool support.
        
        Yields:
            - ("content", text, delta_type) for normal content tokens
            - ("tool_calls", list[ToolCallRequest]) when tool calls are requested
            - ("done", finish_reason) when the stream ends
        """
        headers = self._get_headers()
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        
        async with self._client.stream("POST", "/chat/completions", headers=headers, json=payload) as response:
            if response.status_code == 429:
                logger.warning("rate_limited_stream_tools", model=model, status=429)
                raise RateLimitError(f"Rate limited during stream with tools")
            
            if response.status_code >= 400:
                text = await response.aread()
                logger.error("api_error_stream_tools", model=model, status=response.status_code)
                raise OpenRouterError(f"{response.status_code} {text.decode(errors='replace')}")
            
            # Accumulate tool calls across chunks
            tool_calls_acc: dict[int, dict[str, Any]] = {}
            finish_reason = None
            
            async for line in response.aiter_lines():
                if not line or not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if data_str == "[DONE]":
                    break
                
                try:
                    data = json.loads(data_str)
                except Exception:
                    continue
                
                choices = data.get("choices")
                if not isinstance(choices, list) or not choices:
                    continue
                
                choice = choices[0]
                finish_reason = choice.get("finish_reason")
                delta = choice.get("delta", {})
                
                # Handle content tokens
                delta_text, delta_type = _extract_delta_info(data_str)
                if delta_text:
                    yield ("content", delta_text, delta_type)
                
                # Handle tool calls (accumulate across chunks)
                delta_tool_calls = delta.get("tool_calls")
                if delta_tool_calls:
                    for tc in delta_tool_calls:
                        idx = tc.get("index", 0)
                        if idx not in tool_calls_acc:
                            tool_calls_acc[idx] = {
                                "id": tc.get("id", ""),
                                "type": tc.get("type", "function"),
                                "function": {"name": "", "arguments": ""}
                            }
                        # Merge function data
                        fn = tc.get("function", {})
                        if fn.get("name"):
                            tool_calls_acc[idx]["function"]["name"] = fn["name"]
                        if fn.get("arguments"):
                            tool_calls_acc[idx]["function"]["arguments"] += fn["arguments"]
            
            # If we accumulated tool calls, yield them
            if tool_calls_acc:
                tool_call_requests = []
                for idx in sorted(tool_calls_acc.keys()):
                    tc = tool_calls_acc[idx]
                    try:
                        args = json.loads(tc["function"]["arguments"]) if tc["function"]["arguments"] else {}
                    except Exception:
                        args = {}
                    tool_call_requests.append(ToolCallRequest(
                        id=tc.get("id", f"call_{idx}"),
                        name=tc["function"]["name"],
                        arguments=args
                    ))
                yield ("tool_calls", tool_call_requests)
            
            yield ("done", finish_reason or "stop")


@dataclass
class ToolCallRequest:
    """Represents a tool call requested by the model."""
    id: str
    name: str
    arguments: dict[str, Any]


def _extract_message_content(data: dict[str, Any]) -> str:
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise OpenRouterError("No choices returned by OpenRouter")
    message = choices[0].get("message", {})
    
    # Prioritize content, then reasoning if content is empty
    content = message.get("content")
    reasoning = message.get("reasoning")
    
    if isinstance(content, str) and content:
        return content
    if isinstance(reasoning, str):
        return reasoning
    
    if isinstance(content, list):
        fragments: list[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text" and isinstance(item.get("text"), str):
                fragments.append(item["text"])
        if fragments:
            return "\n".join(fragments)
            
    raise OpenRouterError("No textual content returned by OpenRouter")


def _extract_delta_info(raw_data: str) -> tuple[str, str]:
    """Returns (text, type) where type is 'content' or 'reasoning'."""
    try:
        data = json.loads(raw_data)
    except Exception:
        return "", "content"
    
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        return "", "content"
    
    delta = choices[0].get("delta", {})
    
    # Check for direct content
    content = delta.get("content")
    if isinstance(content, str) and content:
        return content, "content"
        
    # Check for reasoning field (used by DeepSeek R1 and others)
    reasoning = delta.get("reasoning")
    if isinstance(reasoning, str) and reasoning:
        return reasoning, "reasoning"
        
    # Check for list format content
    if isinstance(content, list):
        fragments: list[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text" and isinstance(item.get("text"), str):
                fragments.append(item["text"])
        if fragments:
            return "".join(fragments), "content"
            
    return "", "content"
