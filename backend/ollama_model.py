"""把 Ollama 偶发写进正文的工具调用，还原成 Agents SDK 能执行的函数调用。"""

from __future__ import annotations

import json
import uuid
from typing import Any

from agents import OpenAIChatCompletionsModel
from agents.items import ModelResponse, TResponseInputItem
from agents.models.interface import ModelTracing
from agents.tool import Tool
from openai.types.responses import ResponseFunctionToolCall, ResponseOutputMessage


def _tool_names(tools: list[Tool]) -> set[str]:
    names: set[str] = set()
    for tool in tools:
        name = getattr(tool, "name", None)
        if isinstance(name, str) and name:
            names.add(name)
    return names


def _message_text(item: Any) -> str:
    if not isinstance(item, ResponseOutputMessage):
        return ""
    parts: list[str] = []
    for content in item.content:
        text = getattr(content, "text", None)
        if isinstance(text, str):
            parts.append(text)
    return "".join(parts)


def extract_tool_calls_from_text(text: str, allowed_names: set[str]) -> list[dict[str, Any]]:
    """从模型正文里抽出 name/arguments 结构的工具调用。"""
    decoder = json.JSONDecoder()
    calls: list[dict[str, Any]] = []
    index = 0
    while index < len(text):
        if text[index] != "{":
            index += 1
            continue
        try:
            payload, offset = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            index += 1
            continue
        if (
            isinstance(payload, dict)
            and payload.get("name") in allowed_names
            and isinstance(payload.get("arguments"), dict)
        ):
            calls.append(payload)
            index += offset
            continue
        index += 1
    return calls


def response_has_function_call(response: ModelResponse) -> bool:
    return any(getattr(item, "type", None) == "function_call" for item in response.output)


def coerce_text_tool_calls(response: ModelResponse, tools: list[Tool]) -> ModelResponse:
    """如果模型把工具调用写进了正文，就改写成正式的 function_call。"""
    if not tools or response_has_function_call(response):
        return response

    allowed_names = _tool_names(tools)
    extracted: list[dict[str, Any]] = []
    for item in response.output:
        extracted.extend(extract_tool_calls_from_text(_message_text(item), allowed_names))
    if not extracted:
        return response

    output = [
        ResponseFunctionToolCall(
            arguments=json.dumps(call["arguments"], ensure_ascii=False),
            call_id=f"call_{uuid.uuid4().hex[:12]}",
            name=call["name"],
            type="function_call",
        )
        for call in extracted
    ]
    return ModelResponse(
        output=output,
        usage=response.usage,
        response_id=response.response_id,
        request_id=response.request_id,
        raw_usage=response.raw_usage,
    )


class OllamaToolCallModel(OpenAIChatCompletionsModel):
    """兼容 Ollama 的 Chat Completions 接口，并纠正不稳定的工具调用格式。"""

    async def get_response(
        self,
        system_instructions: str | None,
        input: str | list[TResponseInputItem],
        model_settings,
        tools: list[Tool],
        output_schema,
        handoffs,
        tracing: ModelTracing,
        previous_response_id: str | None = None,
        conversation_id: str | None = None,
        prompt=None,
    ) -> ModelResponse:
        response: ModelResponse | None = None
        for _ in range(3):
            response = await super().get_response(
                system_instructions,
                input,
                model_settings,
                tools,
                output_schema,
                handoffs,
                tracing,
                previous_response_id=previous_response_id,
                conversation_id=conversation_id,
                prompt=prompt,
            )
            if not tools or response_has_function_call(response):
                return response
            coerced = coerce_text_tool_calls(response, tools)
            if coerced is not response:
                return coerced
        return response if response is not None else await super().get_response(
            system_instructions,
            input,
            model_settings,
            tools,
            output_schema,
            handoffs,
            tracing,
            previous_response_id=previous_response_id,
            conversation_id=conversation_id,
            prompt=prompt,
        )
