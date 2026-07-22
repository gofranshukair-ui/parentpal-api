#!/usr/bin/env python3
"""Promote a registered user to curator admin."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.db.database import SessionLocal
from app.services.auth_service import get_user_by_email


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email", help="Email of the user to promote")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    db = SessionLocal()
    try:
        user = get_user_by_email(db, args.email)
        if user is None:
            print(f"User not found: {args.email}", file=sys.stderr)
            return 1
        user.is_admin = True
        db.commit()
    finally:
        db.close()

    print(f"Promoted {args.email} to admin.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
