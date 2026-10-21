import json
from pathlib import Path
import pytest
from intelligence.question_detector import QuestionDetector

CORPUS = json.loads((Path(__file__).parents[1] / "fixtures/questions.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("text,expected", [(t, key.endswith("questions"))
                         for key, texts in CORPUS.items() for t in texts])
def test_multilingual_corpus(text, expected):
    result = QuestionDetector().detect(text)
    assert result.is_question == expected
    assert 0 <= result.confidence <= 1


def test_ambiguous_and_thresholds():
    assert not QuestionDetector().detect("I'm curious about your method.").is_question
    assert QuestionDetector().detect("I'm curious about your method.").confidence > .25
    with pytest.raises(ValueError):
        QuestionDetector(.2, .8)
