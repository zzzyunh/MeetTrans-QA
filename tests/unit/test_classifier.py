import pytest
from intelligence.question_classifier import LLMQuestionClassifier
from intelligence.question_detector import QuestionDetector
from tests.fakes import FakeLLMClient


@pytest.mark.parametrize("text", [f"{prefix} {topic}." for prefix in
    ["I'm curious about", "I'd like to understand", "I wonder about", "Maybe you can clarify", "Tell us more about"]
    for topic in ["the method", "the experiment", "the threshold", "the pipeline", "the architecture",
                  "the dataset", "the baseline", "the limitations", "the results", "the assumptions"]])
def test_50_implicit_requests(text):
    client = FakeLLMClient()
    detector = QuestionDetector(classifier=LLMQuestionClassifier(client))
    result = detector.detect(text)
    assert result.is_question
    assert len(client.requests) == (1 if result.detector == "llm" else 0)


def test_clear_cases_skip_network_cache_and_bound():
    client = FakeLLMClient()
    classifier = LLMQuestionClassifier(client, capacity=2)
    detector = QuestionDetector(classifier=classifier)
    assert detector.detect("Why does ATC work?").detector == "rules"
    assert not detector.detect("We use ATC.").is_question
    assert client.requests == []
    detector.detect("I'm curious about ATC.")
    detector.detect("I'M CURIOUS ABOUT ATC.")
    assert len(client.requests) == 1
    for i in range(4):
        detector.detect(f"I'm curious about method {i}.")
    assert len(classifier.cache) == 2


@pytest.mark.parametrize("output", ["not JSON", "[]", '{}',
    '{"is_question":"yes","confidence":0.9}', '{"is_question":true,"confidence":2}',
    '{"is_question":true,"confidence":NaN}', '{"is_question":true,"confidence":true}',
    '{"is_question":true,"confidence":0.9,"normalized_question":123}'])
def test_malformed_safe_fallback(output):
    class Malformed:
        def chat(self, *args, **kwargs):
            return output
    result = LLMQuestionClassifier(Malformed()).classify("I'm curious about ATC")
    assert not result.is_question and result.detector == "rules"
