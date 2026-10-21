import httpx
import pytest
from llm.openai_compatible import OpenAICompatibleClient


def config():
    return {"answer_model": "test", "base_url": "http://localhost/v1", "retries": 1}


def test_http_sse_and_json():
    def respond(request):
        if b'"stream":true' in request.content:
            return httpx.Response(200, text='data: {"choices":[{"delta":{"content":"Hi"}}]}\n\ndata: [DONE]\n\n')
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
    client = OpenAICompatibleClient(config(), transport=httpx.MockTransport(respond))
    assert list(client.stream_chat([])) == ["Hi"]
    assert client.chat([]) == "ok"


def test_retry_and_no_retry_after_streaming():
    count = [0]
    def respond(request):
        count[0] += 1
        return httpx.Response(503 if count[0] == 1 else 200,
                             json={"choices": [{"message": {"content": "ok"}}]})
    client = OpenAICompatibleClient(config(), transport=httpx.MockTransport(respond))
    assert client.chat([]) == "ok"
    assert count[0] == 2
    def unauthorized(request):
        return httpx.Response(401)
    client = OpenAICompatibleClient(config(), transport=httpx.MockTransport(unauthorized))
    with pytest.raises(httpx.HTTPStatusError):
        client.chat([])


def test_auto_thinking_and_response_metadata():
    import json
    def respond(request):
        body = json.loads(request.content)
        assert body["thinking"] == {"type": "disabled"}
        if body["stream"]:
            return httpx.Response(200, text=(
                'data: {"model":"deepseek-flash","choices":[{"delta":{"content":"Hi"}}]}\n\n'
                'data: {"choices":[],"usage":{"prompt_tokens":5,"completion_tokens":1}}\n\n'
                'data: [DONE]\n\n'))
        return httpx.Response(200, json={"model": "deepseek-flash", "usage": {"total_tokens": 6},
            "choices": [{"message": {"content": "ok"}}]})
    client = OpenAICompatibleClient({"answer_model": "deepseek-flash",
        "base_url": "https://api.deepseek.com/v1", "thinking_style": "auto"},
        transport=httpx.MockTransport(respond))
    assert client.chat([]) == "ok"
    assert client.last_usage == {"total_tokens": 6}
    assert list(client.stream_chat([])) == ["Hi"]
    assert client.last_usage == {"prompt_tokens": 5, "completion_tokens": 1}
    assert client.last_response_model == "deepseek-flash"
