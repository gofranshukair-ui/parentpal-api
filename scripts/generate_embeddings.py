#!/usr/bin/env python3
"""Generate OpenAI embeddings for knowledge documents."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
VENV_PYTHON = PROJECT_ROOT / ".venv" / "bin" / "python"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _reexec_with_project_venv_if_needed() -> None:
    if not VENV_PYTHON.exists():
        return
    if Path(sys.executable).resolve() == VENV_PYTHON.resolve():
        return
    try:
        import sqlalchemy  # noqa: F401
    except ModuleNotFoundError:
        os.execv(str(VENV_PYTHON), [str(VENV_PYTHON), *sys.argv])


_reexec_with_project_venv_if_needed()

from app.db.database import SessionLocal
from app.db.types import detect_embedding_storage
from app.services.embedding_service import EmbeddingServiceError, embed_knowledge_documents


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--document-id",
        action="append",
        type=int,
        dest="document_ids",
        help="Restrict embedding generation to specific document IDs",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    db = SessionLocal()
    try:
        detect_embedding_storage(db)
        count = embed_knowledge_documents(db, document_ids=args.document_ids)
    except EmbeddingServiceError as exc:
        print(f"Embedding generation failed: {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()

    print(f"Generated embeddings for {count} document(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
