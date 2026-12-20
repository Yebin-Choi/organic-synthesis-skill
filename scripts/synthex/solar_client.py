"""SynthEx 를 Solar Pro 4 로 돌리기 위한 어댑터.

제출본 SynthEx 는 Gemini 하나만 공급자로 둔다. 강의자료 6.1 은 SynthEx 안쪽
경로 추론 모델을 Solar Pro 4 로 두는 설정을 쓴다. 저자 코드는 한 줄도 고치지
않고, synthex.llm 이 정한 LLMClient 규약만 지켜 같은 자리에 끼운다.

Upstage 는 OpenAI 호환 엔드포인트라 메시지와 도구와 json_schema 가 그대로 간다.
"""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any

import httpx

from synthex.llm import LLMRequest, LLMResponse, LLMUsage, Message, ToolCall

ENDPOINT = "https://api.upstage.ai/v1/chat/completions"


def _read_key() -> str:
    key = os.environ.get("UPSTAGE_API_KEY", "").strip()
    if key:
        return key
    path = os.path.expanduser("~/.upstage_key")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as handle:
            key = handle.read().strip()
    if not key:
        raise RuntimeError("UPSTAGE_API_KEY 가 없다")
    return key


class SolarClient:
    """Gemini 어댑터와 같은 자리에 들어가는 Solar 어댑터."""

    def __init__(
        self,
        model: str = "solar-pro-4",
        *,
        api_key: str | None = None,
        use_vertex_ai: bool = False,
        timeout_seconds: float = 600,
        max_attempts: int = 3,
        thinking_level: str | None = None,
    ) -> None:
        # use_vertex_ai 는 Gemini 쪽 인자다. 같은 자리에 끼우려고 받기만 한다.
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.max_attempts = max_attempts
        self.thinking_level = thinking_level
        self._key = api_key or _read_key()

    @staticmethod
    def _message(message: Message) -> dict[str, Any]:
        if message.role == "tool":
            return {
                "role": "tool",
                "tool_call_id": message.tool_call_id or message.name or "tool",
                "content": message.content,
            }
        out: dict[str, Any] = {"role": message.role, "content": message.content}
        if message.tool_calls:
            out["tool_calls"] = [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {
                        "name": call.name,
                        "arguments": json.dumps(call.arguments, ensure_ascii=False),
                    },
                }
                for call in message.tool_calls
            ]
            # OpenAI 규약에서 tool_calls 가 있는 턴의 content 는 비어도 된다.
            out["content"] = message.content or None
        return out

    def _payload(self, request: LLMRequest) -> dict[str, Any]:
        messages = [{"role": "system", "content": request.system}]
        messages += [self._message(m) for m in request.messages]
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": request.temperature,
        }
        level = request.thinking_level or self.thinking_level
        if level is not None:
            payload["reasoning_effort"] = {
                "minimal": "low",
                "low": "low",
                "medium": "medium",
                "high": "high",
            }[level]
        if request.tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.parameters,
                    },
                }
                for tool in request.tools
            ]
        if request.response_schema is not None:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "response", "schema": request.response_schema},
            }
        return payload

    async def generate(self, request: LLMRequest) -> LLMResponse:
        payload = self._payload(request)
        headers = {"Authorization": f"Bearer {self._key}", "Content-Type": "application/json"}
        last_error: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    response = await client.post(ENDPOINT, headers=headers, json=payload)
                if response.status_code >= 400:
                    raise RuntimeError(f"Solar {response.status_code}: {response.text[:400]}")
                body = response.json()
                choice = body["choices"][0]["message"]
                calls: list[ToolCall] = []
                for index, call in enumerate(choice.get("tool_calls") or []):
                    function = call.get("function") or {}
                    raw = function.get("arguments") or "{}"
                    try:
                        arguments = json.loads(raw)
                    except json.JSONDecodeError:
                        arguments = {}
                    calls.append(
                        ToolCall(
                            id=call.get("id") or f"solar-call-{index}",
                            name=function.get("name") or "",
                            arguments=arguments,
                        )
                    )
                raw_usage = body.get("usage") or {}
                usage = LLMUsage(
                    input_tokens=raw_usage.get("prompt_tokens"),
                    output_tokens=raw_usage.get("completion_tokens"),
                    total_tokens=raw_usage.get("total_tokens"),
                )
                return LLMResponse(
                    text=choice.get("content") or "",
                    tool_calls=tuple(calls),
                    usage=usage,
                    model=body.get("model") or self.model,
                )
            except Exception as exc:  # noqa: BLE001 - 저자 어댑터와 같은 재시도 방식
                last_error = exc
                if attempt < self.max_attempts:
                    await asyncio.sleep(5 * attempt)
        assert last_error is not None
        raise last_error


__all__ = ["SolarClient"]
