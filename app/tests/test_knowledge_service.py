from app.models.knowledge import KnowledgeDocument
from app.schemas.knowledge import KnowledgeDocumentIngestRecord
from app.services.knowledge_service import (
    create_document,
    delete_document,
    get_knowledge_stats,
    list_documents,
)


def test_create_and_list_document(db_session) -> None:
    record = KnowledgeDocumentIngestRecord(
        category="child_development",
        subcategory="sleep",
        title="Sleep tips",
        content="Keep a calm routine.",
        source_name="ParentPal",
        source_url="https://example.com/sleep",
        safety_level="general",
    )
    document = create_document(db_session, record)
    assert document.id is not None

    result = list_documents(db_session, category="child_development")
    assert result.total == 1
    assert result.items[0].title == "Sleep tips"
    assert result.items[0].has_embedding is False


def test_delete_document(db_session) -> None:
    document = KnowledgeDocument(
        category="sos",
        subcategory="behavior",
        title="Test",
        content="Content",
        source_name="ParentPal",
        source_url="https://example.com",
        safety_level="sensitive",
    )
    db_session.add(document)
    db_session.commit()
    db_session.refresh(document)

    delete_document(db_session, document.id)
    assert db_session.get(KnowledgeDocument, document.id) is None


def test_get_knowledge_stats(db_session) -> None:
    stats = get_knowledge_stats(db_session)
    assert stats.total_documents >= 0
    assert stats.storage_mode in {"pgvector", "jsonb"}
