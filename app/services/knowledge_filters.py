from sqlalchemy import and_, or_


def age_range_matches(document_model, age_months: int):
    """Match universal docs (no range) or docs whose range includes age_months."""
    return or_(
        and_(
            document_model.age_min_months.is_(None),
            document_model.age_max_months.is_(None),
        ),
        and_(
            document_model.age_min_months.is_not(None),
            document_model.age_max_months.is_not(None),
            document_model.age_min_months <= age_months,
            document_model.age_max_months >= age_months,
        ),
    )
