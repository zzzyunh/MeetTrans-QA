class FakeLLMClient:
    model = "fake"

    def __init__(self, tokens=None, failure=None):
        self.tokens = tokens or ["The threshold ", "is 0.73 [1]."]
        self.failure = failure
        self.requests = []

    def stream_chat(self, messages, **kwargs):
        self.requests.append(messages)
        if self.failure:
            raise self.failure
        yield from self.tokens

    def chat(self, messages, **kwargs):
        self.requests.append(messages)
        return '{"is_question": true, "confidence": 0.9, "normalized_question": "Explain your method"}'
