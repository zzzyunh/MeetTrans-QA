from typing import Protocol, Iterable


class LLMClient(Protocol):
    model: str

    def chat(self, messages: list[dict], **kwargs) -> str: ...

    def stream_chat(self, messages: list[dict], **kwargs) -> Iterable[str]: ...
