import re

EN_PREFIX = re.compile(r"^(?:what|why|when|where|who|which|how|can\s+(?:you|we|i)|could\s+(?:you|we|i)|would\s+you|do\s+you|does\b|did\b|is\b|are\b|will\b|should\b)\b", re.I)
EN_REQUEST = re.compile(r"^(?:please\s+)?(?:tell\s+(?:me|us)|explain|describe|clarify|walk\s+(?:us|me)\s+through|introduce|compare)\b", re.I)
EN_INTERROGATIVE = re.compile(r"\b(?:what|why|when|where|who|which|how)\b", re.I)
ZH_PREFIX = re.compile(r"^(?:请问|为什么|为何|怎么|如何|什么|哪|谁|是否|能否|能不能|可不可以)")
ZH_REQUEST = re.compile(r"^(?:请(?:解释|说明|介绍|比较)|讲一下|介绍一下|解释一下|说明一下)")
ZH_INTERROGATIVE = re.compile(r"什么|为什么|为何|怎么|如何|哪|谁|是否|能否|能不能|可不可以|多少|多高|多大|多久|[吗么嘛呢][？?。！!]*$")
IMPLICIT = re.compile(r"\b(?:curious|wonder|wondering|like to (?:understand|know)|can clarify|tell us more)\b|想了解|想知道|好奇|能解释", re.I)


def score_question(text):
    text = text.strip()
    score, reasons = 0.0, []
    if re.search(r"[?？][\"”’')）]*$", text):
        score += .60
        reasons.append("question punctuation")
    prefix = bool(EN_PREFIX.search(text) or ZH_PREFIX.search(text))
    request = bool(EN_REQUEST.search(text) or ZH_REQUEST.search(text))
    interrogative = bool(EN_INTERROGATIVE.search(text) or ZH_INTERROGATIVE.search(text))
    if prefix:
        score += .35
        reasons.append("question prefix")
    if request:
        score += .30
        reasons.append("request verb")
    if interrogative:
        score += .25
        reasons.append("interrogative")
    # An imperative is a direct request even without ASR punctuation.
    if request:
        score = max(score, .85)
    if IMPLICIT.search(text):
        score = max(score, .40)
        reasons.append("implicit request")
    return min(score, 1.0), ", ".join(reasons) or "statement"
