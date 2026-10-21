from .models import QuestionDetectionResult
from .question_rules import score_question


class QuestionDetector:
    def __init__(self, rule_accept_threshold=.8, rule_reject_threshold=.25, classifier=None):
        if not 0 <= rule_reject_threshold < rule_accept_threshold <= 1:
            raise ValueError("invalid question detection thresholds")
        self.accept, self.reject = rule_accept_threshold, rule_reject_threshold
        self.classifier = classifier

    def detect(self, utterance):
        text = utterance if isinstance(utterance, str) else utterance.text
        text = " ".join(text.split())
        score, reason = score_question(text)
        if score >= self.accept:
            return QuestionDetectionResult(True, score, text, reason=reason)
        if self.reject < score < self.accept and self.classifier:
            return self.classifier.classify(text, score)
        return QuestionDetectionResult(False, score, reason=reason)
