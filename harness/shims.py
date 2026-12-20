"""Anthropic SDK stand-ins that route the memory stores' own LLM calls through our LLMClient.

Mem0's AnthropicLLM and Graphiti's AnthropicClient each hold an SDK client in `.client` and call
`client.messages.create(**kwargs)`. We swap that object for these shims, so every store call is logged,
metered, size-guarded, and stripped of temperature/top_p/top_k (Mem0 sends temperature for Haiku models).
The shims return real `anthropic.types.Message` objects, so the stores' parsing code runs unchanged.
"""
from __future__ import annotations

import asyncio
from typing import Any, Callable

from anthropic.types import Message

from .llm import LLMClient


class _Messages:
    def __init__(self, llm: LLMClient, role: str, tags: Callable[[], dict[str, Any]]):
        self.llm, self.role, self.tags = llm, role, tags

    def create(self, **kwargs: Any) -> Message:
        resp = self.llm.call(self.role, kwargs, self.tags())
        return Message.model_validate(resp)


class _AsyncMessages(_Messages):
    async def create(self, **kwargs: Any) -> Message:  # type: ignore[override]
        resp = await asyncio.to_thread(self.llm.call, self.role, kwargs, self.tags())
        return Message.model_validate(resp)


class AnthropicShim:
    def __init__(self, llm: LLMClient, role: str, tags: Callable[[], dict[str, Any]]):
        self.messages = _Messages(llm, role, tags)


class AsyncAnthropicShim:
    def __init__(self, llm: LLMClient, role: str, tags: Callable[[], dict[str, Any]]):
        self.messages = _AsyncMessages(llm, role, tags)
