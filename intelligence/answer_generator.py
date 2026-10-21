import logging
import time
from .context_builder import ContextBuilder
from .models import AnswerResult

log = logging.getLogger(__name__)


class AnswerGenerator:
    def __init__(self, client, max_tokens=512):
        self.client, self.max_tokens = client, max_tokens

    def generate(self, request, on_chunk, cancel):
        start, parts = time.perf_counter(), []
        stream = self.client.stream_chat(ContextBuilder.messages(request), cancel=cancel,
                                         max_tokens=self.max_tokens, temperature=.3)
        try:
            for chunk in stream:
                if cancel.is_set():
                    return None
                if not parts:
                    log.info("answer_ttft_ms=%.1f", (time.perf_counter() - start) * 1000)
                parts.append(chunk)
                on_chunk(chunk)
                if sum(map(len, parts)) > 20000:
                    break
        finally:
            close = getattr(stream, "close", None)
            if close:
                close()
        if cancel.is_set():
            return None
        result = AnswerResult("".join(parts), None, request.retrieved_chunks,
                              self.client.model, (time.perf_counter() - start) * 1000)
        if not result.answer.strip():
            raise RuntimeError("Answer API returned no text")
        log.info("answer_total_ms=%.1f model=%s", result.latency_ms, result.model)
        return result
