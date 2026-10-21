from intelligence.context_builder import ContextBuilder
from rag.models import RetrievedChunk


def test_budget_preserves_question_and_source_numbers():
    chunks = [RetrievedChunk(str(i), "doc", "paper.pdf", "资料" * 5000) for i in range(10)]
    builder = ContextBuilder(6000)
    request = builder.build("What is ATC?", persona_context="p" * 10000,
        session_context="s" * 10000, conversation=["c" * 10000] * 10, retrieved_chunks=chunks)
    messages = builder.messages(request)
    assert sum(len(m["content"].encode("utf-8")) for m in messages) <= 6000
    assert request.question == "What is ATC?"
    assert request.retrieved_chunks
    assert "[Evidence 1]" in messages[1]["content"]
