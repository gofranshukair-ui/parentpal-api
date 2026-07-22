import pytest

from app.services.guidance_safety import SafetyViolationError, validate_guidance_question


def test_validate_guidance_question_accepts_normal_question() -> None:
    validate_guidance_question("How can I support my toddler's language development?")


def test_validate_guidance_question_rejects_emergency() -> None:
    with pytest.raises(SafetyViolationError) as exc_info:
        validate_guidance_question("My child is choking right now")
    assert exc_info.value.code == "emergency_detected"


def test_validate_guidance_question_rejects_diagnosis_request() -> None:
    with pytest.raises(SafetyViolationError) as exc_info:
        validate_guidance_question("Can you diagnose autism from these symptoms?")
    assert exc_info.value.code == "medical_diagnosis_request"
