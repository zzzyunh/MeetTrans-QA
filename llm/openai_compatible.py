import json
import logging
import time
import httpx
from config.settings import APIKeyConfigurationError, validate_api_key_env
from config.credentials import resolve_api_key, missing_api_key_message, is_local_api

log = logging.getLogger(__name__)


class OpenAICompatibleClient:
    """Small OpenAI-compatible transport; retries only before streaming starts."""
    def __init__(self, config, model=None, transport=None):
        self.config = dict(config)
        self.model = model or config["answer_model"]
        self.url = config["base_url"].rstrip("/") + "/chat/completions"
        self.transport = transport
        self.last_usage = {}
        self.last_response_model = None

    def _client(self):
        env_name = validate_api_key_env(self.config.get("api_key_env", "DEEPSEEK_API_KEY"))
        key = resolve_api_key(env_name)
        if not key and not self.transport and not is_local_api(self.url):
            raise APIKeyConfigurationError(missing_api_key_message(env_name))
        return httpx.Client(headers={"Authorization": f"Bearer {key or 'local'}"},
                            timeout=httpx.Timeout(self.config.get("timeout_seconds", 30), connect=5),
                            transport=self.transport)

    def _payload(self, messages, streaming, kwargs):
        payload = {"model": self.model, "messages": messages, "stream": streaming, **kwargs}
        style = self.config.get("thinking_style", "off")
        if style != "off":
            from translator import thinking_disable_body, resolve_thinking_style
            style = resolve_thinking_style(style, self.config["base_url"], self.model)
            payload.update(thinking_disable_body(style))
        return payload

    def chat(self, messages, **kwargs):
        self.last_usage = {}
        with self._client() as client:
            for attempt in range(self.config.get("retries", 2) + 1):
                try:
                    response = client.post(self.url, json=self._payload(messages, False, kwargs))
                    response.raise_for_status()
                    result = response.json()
                    self.last_usage = result.get("usage") or {}
                    self.last_response_model = result.get("model")
                    log.info("llm_complete model=%s usage=%s", self.model, result.get("usage", {}))
                    return result["choices"][0]["message"]["content"] or ""
                except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                    if not self._retryable(exc, attempt):
                        raise
                    time.sleep(min(.25 * 2 ** attempt, 2))

    def _retryable(self, exc, attempt):
        return (attempt < self.config.get("retries", 2) and
                (not isinstance(exc, httpx.HTTPStatusError) or
                 exc.response.status_code == 429 or exc.response.status_code >= 500))

    def stream_chat(self, messages, cancel=None, **kwargs):
        self.last_usage = {}
        with self._client() as client:
            for attempt in range(self.config.get("retries", 2) + 1):
                emitted = False
                if cancel and cancel.is_set():
                    return
                try:
                    with client.stream("POST", self.url, json=self._payload(messages, True, kwargs)) as response:
                        response.raise_for_status()
                        for line in response.iter_lines():
                            if cancel and cancel.is_set():
                                return
                            if not line.startswith("data:"):
                                continue
                            data = line[5:].strip()
                            if data == "[DONE]":
                                return
                            payload = json.loads(data)
                            if payload.get("model"):
                                self.last_response_model = payload["model"]
                            if payload.get("usage"):
                                self.last_usage = payload["usage"]
                                log.info("llm_stream_usage model=%s usage=%s", self.model, payload["usage"])
                            for choice in payload.get("choices", []):
                                token = choice.get("delta", {}).get("content")
                                if token:
                                    emitted = True
                                    yield token
                    return
                except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                    if emitted or not self._retryable(exc, attempt):
                        raise
                    if cancel:
                        if cancel.wait(min(.25 * 2 ** attempt, 2)):
                            return
                    else:
                        time.sleep(min(.25 * 2 ** attempt, 2))
