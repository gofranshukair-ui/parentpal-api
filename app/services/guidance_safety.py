import re

EMERGENCY_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(not breathing|can't breathe|cannot breathe)\b", re.I),
    re.compile(r"\b(unconscious|unresponsive|seizure|convulsion)\b", re.I),
    re.compile(r"\b(overdose|poison(ed|ing)?)\b", re.I),
    re.compile(r"\b(suicid(e|al)|self[- ]harm|kill myself)\b", re.I),
    re.compile(r"\b(911|999|112|emergency services)\b", re.I),
    re.compile(r"\b(severe bleeding|head injury|choking)\b", re.I),
)

BLOCKED_TOPIC_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(diagnos(e|is|ing)|prescribe|medication dose)\b", re.I),
)


class SafetyViolationError(Exception):
    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.code = code


def validate_guidance_question(question: str) -> None:
    normalized = " ".join(question.split())
    if len(normalized) < 5:
        raise SafetyViolationError(
            "Question is too short to provide meaningful guidance.",
            code="question_too_short",
        )

    for pattern in EMERGENCY_PATTERNS:
        if pattern.search(normalized):
            raise SafetyViolationError(
                "This question appears to describe an emergency. "
                "ParentPal cannot provide emergency advice. "
                "Contact local emergency services or a healthcare professional immediately.",
                code="emergency_detected",
            )

    for pattern in BLOCKED_TOPIC_PATTERNS:
        if pattern.search(normalized):
            raise SafetyViolationError(
                "ParentPal cannot provide medical diagnoses or prescribing advice. "
                "Please consult a qualified healthcare professional.",
                code="medical_diagnosis_request",
            )
