import json

import pytest

from app.models.knowledge import CONTENT_TYPE_SKILL_MASTERED, KnowledgeDocument
from app.services.knowledge_service import KnowledgeIngestError, ingest_jsonl_content

SAMPLE_RECORD = {
    "category": "child_development",
    "subcategory": "language",
    "title": "Sample title",
    "content": "Sample content for validation.",
    "source_name": "ParentPal",
    "source_url": "https://example.com/sample",
    "safety_level": "general",
}


def test_ingest_jsonl_content_success(db_session) -> None:
    content = json.dumps(SAMPLE_RECORD) + "\n" + json.dumps({**SAMPLE_RECORD, "title": "Second"})
    inserted = ingest_jsonl_content(db_session, content)
    assert inserted == 2


def test_ingest_jsonl_content_missing_field(db_session) -> None:
    payload = SAMPLE_RECORD.copy()
    del payload["title"]
    content = json.dumps(payload)
    with pytest.raises(KnowledgeIngestError, match="missing fields"):
        ingest_jsonl_content(db_session, content)


def test_ingest_jsonl_content_invalid_age_range(db_session) -> None:
    payload = {**SAMPLE_RECORD, "age_min_months": 36, "age_max_months": 12}
    content = json.dumps(payload)
    with pytest.raises(KnowledgeIngestError):
        ingest_jsonl_content(db_session, content)


def test_ingest_jsonl_content_with_age_range(db_session) -> None:
    payload = {**SAMPLE_RECORD, "age_min_months": 12, "age_max_months": 36}
    content = json.dumps(payload)
    inserted = ingest_jsonl_content(db_session, content)
    assert inserted == 1


def test_ingest_jsonl_content_with_content_type(db_session) -> None:
    payload = {
        **SAMPLE_RECORD,
        "content_type": CONTENT_TYPE_SKILL_MASTERED,
        "age_min_months": 12,
        "age_max_months": 36,
    }
    content = json.dumps(payload)
    inserted = ingest_jsonl_content(db_session, content)
    assert inserted == 1
    document = db_session.query(KnowledgeDocument).one()
    assert document.content_type == CONTENT_TYPE_SKILL_MASTERED


def test_ingest_jsonl_content_invalid_content_type(db_session) -> None:
    payload = {**SAMPLE_RECORD, "content_type": "invalid_type"}
    content = json.dumps(payload)
    with pytest.raises(KnowledgeIngestError):
        ingest_jsonl_content(db_session, content)
