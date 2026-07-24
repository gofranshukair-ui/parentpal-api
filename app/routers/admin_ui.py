from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.core.deps import ADMIN_SESSION_KEY, get_admin_session_user
from app.db.database import get_db
from app.models.user import User
from app.services.auth_service import authenticate_user
from app.services.knowledge_service import (
    KnowledgeIngestError,
    create_document,
    delete_document,
    embed_documents,
    get_knowledge_stats,
    ingest_jsonl_content,
    list_documents,
)
from app.services.rag_generation_service import generate_rag_answer
from app.services.rag_service import search_knowledge_documents
from app.schemas.knowledge import KnowledgeDocumentIngestRecord

router = APIRouter(prefix="/admin", tags=["admin-ui"])

TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def _require_admin(request: Request, db: Session) -> User | RedirectResponse:
    user = get_admin_session_user(request, db)
    if user is None:
        return RedirectResponse(url="/admin/login", status_code=302)
    return user


@router.get("/login", response_class=HTMLResponse)
def admin_login_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "admin/login.html",
        {"error": None},
    )


@router.post("/login", response_model=None)
def admin_login_submit(
    request: Request,
    db: Session = Depends(get_db),
    email: str = Form(...),
    password: str = Form(...),
) -> RedirectResponse | HTMLResponse:
    user = authenticate_user(db, email, password)
    if user is None or not user.is_admin:
        return templates.TemplateResponse(
            request,
            "admin/login.html",
            {"error": "Invalid credentials or insufficient privileges"},
            status_code=401,
        )
    request.session[ADMIN_SESSION_KEY] = user.id
    return RedirectResponse(url="/admin/", status_code=302)


@router.get("/logout")
def admin_logout(request: Request) -> RedirectResponse:
    request.session.clear()
    return RedirectResponse(url="/admin/login", status_code=302)


@router.get("/", response_class=HTMLResponse, response_model=None)
def admin_dashboard(request: Request, db: Session = Depends(get_db)) -> HTMLResponse | RedirectResponse:
    user = _require_admin(request, db)
    if isinstance(user, RedirectResponse):
        return user
    stats = get_knowledge_stats(db)
    return templates.TemplateResponse(
        request,
        "admin/dashboard.html",
        {"user": user, "stats": stats},
    )


@router.get("/documents", response_class=HTMLResponse, response_model=None)
def admin_documents_page(
    request: Request,
    db: Session = Depends(get_db),
    category: str | None = None,
    subcategory: str | None = None,
) -> HTMLResponse | RedirectResponse:
    user = _require_admin(request, db)
    if isinstance(user, RedirectResponse):
        return user
    result = list_documents(db, category=category, subcategory=subcategory, limit=100)
    message = request.query_params.get("message")
    return templates.TemplateResponse(
        request,
        "admin/documents.html",
        {
            "user": user,
            "documents": result.items,
            "total": result.total,
            "category": category or "",
            "subcategory": subcategory or "",
            "message": message,
        },
    )


@router.post("/documents/{document_id}/delete")
def admin_delete_document_action(
    document_id: int,
    request: Request,
    db: Session = Depends(get_db),
) -> RedirectResponse:
    user = _require_admin(request, db)
    if isinstance(user, RedirectResponse):
        return user
    delete_document(db, document_id)
    return RedirectResponse(url="/admin/documents?message=Document+deleted", status_code=302)


@router.post("/embeddings/generate-missing")
def admin_embed_missing(
    request: Request,
    db: Session = Depends(get_db),
) -> RedirectResponse:
    user = _require_admin(request, db)
    if isinstance(user, RedirectResponse):
        return user
    result = list_documents(db, limit=500)
    missing_ids = [item.id for item in result.items if not item.has_embedding]
    count = embed_documents(db, document_ids=missing_ids or None) if missing_ids else 0
    return RedirectResponse(
        url=f"/admin/documents?message=Generated+embeddings+for+{count}+document(s)",
        status_code=302,
    )


@router.get("/ingest", response_class=HTMLResponse, response_model=None)
def admin_ingest_page(request: Request, db: Session = Depends(get_db)) -> HTMLResponse | RedirectResponse:
    user = _require_admin(request, db)
    if isinstance(user, RedirectResponse):
        return user
    return templates.TemplateResponse(
        request,
        "admin/ingest.html",
        {"user": user, "error": None, "success": None},
    )


@router.post("/ingest/document", response_model=None)
def admin_ingest_document(
    request: Request,
    db: Session = Depends(get_db),
    category: str = Form(...),
    subcategory: str = Form(...),
    title: str = Form(...),
    content: str = Form(...),
    source_name: str = Form(...),
    source_url: str = Form(...),
    safety_level: str = Form(...),
    content_type: str = Form("top_of_mind"),
    age_min_months: str = Form(""),
    age_max_months: str = Form(""),
) -> RedirectResponse | HTMLResponse:
    user = _require_admin(request, db)
    if isinstance(user, RedirectResponse):
        return user
    try:
        min_age = int(age_min_months) if age_min_months.strip() else None
        max_age = int(age_max_months) if age_max_months.strip() else None
        record = KnowledgeDocumentIngestRecord(
            category=category,
            subcategory=subcategory,
            title=title,
            content=content,
            source_name=source_name,
            source_url=source_url,
            safety_level=safety_level,
            content_type=content_type,  # type: ignore[arg-type]
            age_min_months=min_age,
            age_max_months=max_age,
        )
        create_document(db, record)
    except Exception as exc:
        return templates.TemplateResponse(
            request,
            "admin/ingest.html",
            {"user": user, "error": str(exc), "success": None},
            status_code=400,
        )
    return RedirectResponse(url="/admin/documents?message=Document+created", status_code=302)


@router.post("/ingest/jsonl", response_model=None)
async def admin_ingest_jsonl_upload(
    request: Request,
    db: Session = Depends(get_db),
    file: UploadFile = Form(...),
) -> RedirectResponse | HTMLResponse:
    user = _require_admin(request, db)
    if isinstance(user, RedirectResponse):
        return user
    content = (await file.read()).decode("utf-8")
    try:
        count = ingest_jsonl_content(db, content)
    except KnowledgeIngestError as exc:
        return templates.TemplateResponse(
            request,
            "admin/ingest.html",
            {"user": user, "error": str(exc), "success": None},
            status_code=400,
        )
    return RedirectResponse(
        url=f"/admin/documents?message=Ingested+{count}+record(s)",
        status_code=302,
    )


@router.get("/search", response_class=HTMLResponse, response_model=None)
def admin_search_page(request: Request, db: Session = Depends(get_db)) -> HTMLResponse | RedirectResponse:
    user = _require_admin(request, db)
    if isinstance(user, RedirectResponse):
        return user
    return templates.TemplateResponse(
        request,
        "admin/search.html",
        {
            "user": user,
            "query": "",
            "category": "",
            "subcategory": "",
            "safety_level": "",
            "top_k": 5,
            "search_result": None,
            "answer_result": None,
            "error": None,
        },
    )


@router.post("/search", response_class=HTMLResponse, response_model=None)
def admin_search_submit(
    request: Request,
    db: Session = Depends(get_db),
    query: str = Form(...),
    category: str = Form(""),
    subcategory: str = Form(""),
    safety_level: str = Form(""),
    top_k: int = Form(5),
    generate_answer: str = Form(""),
) -> HTMLResponse | RedirectResponse:
    user = _require_admin(request, db)
    if isinstance(user, RedirectResponse):
        return user

    search_result = None
    answer_result = None
    error = None

    try:
        search_result = search_knowledge_documents(
            db,
            query=query,
            top_k=top_k,
            category=category or None,
            subcategory=subcategory or None,
            safety_level=safety_level or None,
        )
        if generate_answer == "on":
            answer_result = generate_rag_answer(
                db,
                query=query,
                top_k=top_k,
                category=category or None,
                subcategory=subcategory or None,
                safety_level=safety_level or None,
            )
    except Exception as exc:
        error = str(exc)

    return templates.TemplateResponse(
        request,
        "admin/search.html",
        {
            "user": user,
            "query": query,
            "category": category,
            "subcategory": subcategory,
            "safety_level": safety_level,
            "top_k": top_k,
            "search_result": search_result,
            "answer_result": answer_result,
            "error": error,
        },
    )
