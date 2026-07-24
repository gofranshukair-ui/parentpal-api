from sqlalchemy import select

from app.models.knowledge import KnowledgeDocument
from app.services.knowledge_filters import age_range_matches


def _add_document(
    db_session,
    *,
    title: str,
    age_min_months: int | None = None,
    age_max_months: int | None = None,
) -> KnowledgeDocument:
    document = KnowledgeDocument(
        category="child_development",
        subcategory="language",
        title=title,
        content=f"Content for {title}",
        source_name="ParentPal",
        source_url="https://example.com/doc",
        safety_level="general",
        age_min_months=age_min_months,
        age_max_months=age_max_months,
    )
    db_session.add(document)
    db_session.commit()
    db_session.refresh(document)
    return document


def test_age_range_filter_matches_toddler_and_universal_docs(db_session) -> None:
    toddler_doc = _add_document(db_session, title="Toddler doc", age_min_months=12, age_max_months=36)
    school_doc = _add_document(db_session, title="School doc", age_min_months=60, age_max_months=120)
    universal_doc = _add_document(db_session, title="Universal doc")

    stmt = select(KnowledgeDocument).where(age_range_matches(KnowledgeDocument, 24))
    matched_ids = {doc.id for doc in db_session.scalars(stmt).all()}

    assert toddler_doc.id in matched_ids
    assert universal_doc.id in matched_ids
    assert school_doc.id not in matched_ids


def test_age_range_filter_matches_school_age_doc(db_session) -> None:
    school_doc = _add_document(db_session, title="School age doc", age_min_months=60, age_max_months=120)

    stmt = select(KnowledgeDocument).where(age_range_matches(KnowledgeDocument, 84))
    matched_ids = {doc.id for doc in db_session.scalars(stmt).all()}

    assert school_doc.id in matched_ids
