#!/usr/bin/env python3
"""Ingest knowledge documents from JSONL files into PostgreSQL."""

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
from app.services.knowledge_service import KnowledgeIngestError, ingest_jsonl_content

DEFAULT_DATASETS_DIR = PROJECT_ROOT / "datasets"


def discover_jsonl_files(targets: list[Path]) -> list[Path]:
    files: list[Path] = []
    for target in targets:
        if target.is_dir():
            files.extend(sorted(target.glob("*.jsonl")))
        elif target.is_file():
            files.append(target)
        else:
            raise FileNotFoundError(f"Dataset path not found: {target}")
    return files


def ingest_files(paths: list[Path], *, dry_run: bool) -> tuple[int, int]:
    db = SessionLocal()
    total_records = 0
    total_inserted = 0
    try:
        for path in paths:
            content = path.read_text(encoding="utf-8")
            line_count = sum(1 for line in content.splitlines() if line.strip())
            if dry_run:
                total_records += line_count
                total_inserted += line_count
                print(f"Validated {line_count} record(s) from {path.name}")
                continue
            try:
                inserted = ingest_jsonl_content(db, content)
            except KnowledgeIngestError as exc:
                db.rollback()
                raise ValueError(str(exc)) from exc
            total_records += line_count
            total_inserted += inserted
            print(f"Inserted {inserted} record(s) from {path.name}")
    finally:
        db.close()
    return total_records, total_inserted


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="JSONL files or directories to ingest (defaults to datasets/)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate files without writing to the database",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    targets = args.paths or [DEFAULT_DATASETS_DIR]
    files = discover_jsonl_files(targets)
    if not files:
        print("No JSONL files found.", file=sys.stderr)
        return 1

    try:
        total_records, total_inserted = ingest_files(files, dry_run=args.dry_run)
    except ValueError as exc:
        print(f"Ingestion failed: {exc}", file=sys.stderr)
        return 1

    summary_action = "validated" if args.dry_run else "inserted"
    print(f"Done. {total_inserted}/{total_records} record(s) {summary_action}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
