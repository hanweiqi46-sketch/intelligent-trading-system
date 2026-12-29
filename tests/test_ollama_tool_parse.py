from agents.usage import Usage
from agents.items import ModelResponse
from openai.types.responses import ResponseOutputMessage, ResponseOutputText

from backend.ollama_model import coerce_text_tool_calls, extract_tool_calls_from_text


class DummyTool:
    def __init__(self, name: str):
        self.name = name


def _text_response(text: str) -> ModelResponse:
    message = ResponseOutputMessage(
        id="msg_1",
        content=[ResponseOutputText(annotations=[], text=text, type="output_text")],
        role="assistant",
        status="completed",
        type="message",
    )
    return ModelResponse(output=[message], usage=Usage(), response_id=None)


def test_extract_tool_call_from_garbled_ollama_text():
    text = 'ronics\n{"name": "lookup_share_price", "arguments": {"symbol": "600519"}}\n</tool_call>'
    calls = extract_tool_calls_from_text(text, {"lookup_share_price"})
    assert calls == [{"name": "lookup_share_price", "arguments": {"symbol": "600519"}}]


def test_coerce_text_tool_calls_rewrites_message():
    response = _text_response(
        'oron\n{"name": "lookup_share_price", "arguments": {"symbol": "600519"}}\n</tool_call>'
    )
    coerced = coerce_text_tool_calls(response, [DummyTool("lookup_share_price")])
    assert coerced.output[0].type == "function_call"
    assert coerced.output[0].name == "lookup_share_price"
    assert '"symbol": "600519"' in coerced.output[0].arguments


def test_coerce_leaves_normal_text_unchanged():
    response = _text_response("本轮没有交易。")
    coerced = coerce_text_tool_calls(response, [DummyTool("lookup_share_price")])
    assert coerced is response
