"""CLI script to seed clearly labeled SAMPLE opportunities (is_sample=True) for local testing.

Never presents sample opportunities as real listings. Run with:
  backend/.venv/bin/python database/seed/seed_sample_opportunities.py
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.user import User
from app.services.opportunity_service import seed_clearly_labeled_sample_opportunities


def main() -> None:
    db = SessionLocal()
    try:
        owner = db.scalar(select(User).order_by(User.created_at.asc()).limit(1))
        if not owner:
            print("No user found. Register an account first via /register or /api/v1/auth/register.")
            sys.exit(1)

        items = seed_clearly_labeled_sample_opportunities(
            db, user=owner, correlation_id=f"cli-seed-{uuid.uuid4()}"
        )
        print(f"Seeded/merged {len(items)} clearly labeled SAMPLE opportunities (is_sample=True):")
        for item in items:
            print(f" - [{item.authenticity_status}] {item.employer_name}: {item.title}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
