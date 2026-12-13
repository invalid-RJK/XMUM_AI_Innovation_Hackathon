"""Seed or secure the database explicitly (used for deployments, where startup seeding is off).

    python -m app.seed                     # seed an empty database
    python -m app.seed --rotate-passwords  # give every staff account a new strong password

Passwords: LA_SEED_PASSWORD if set (same for all accounts); otherwise `demo1234` when demo logins
are shown (local), otherwise a new random password per account, printed once. Point DATABASE_URL
at the target database (e.g. from `vercel env pull`) before running.
"""

import argparse
import os
import secrets

from sqlmodel import Session, select

from app.core.config import settings
from app.core.database import create_tables, engine
from app.core.security import hash_password
from app.models import StaffUser
from app.seed.demo_data import DEMO_PASSWORD, DEMO_USERS, seed_demo_data


def _passwords(emails: list[str]) -> dict[str, str]:
    shared = os.environ.get("LA_SEED_PASSWORD")
    if shared:
        return dict.fromkeys(emails, shared)
    if settings.show_demo_logins:
        return dict.fromkeys(emails, DEMO_PASSWORD)
    return {e: secrets.token_urlsafe(12) for e in emails}


def _print(passwords: dict[str, str]) -> None:
    if os.environ.get("LA_SEED_PASSWORD"):
        print("Passwords: the value of LA_SEED_PASSWORD.")
        return
    print("Staff accounts (store these now; they are not shown again):")
    for email, password in passwords.items():
        print(f"  {email:24} {password}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rotate-passwords", action="store_true", help="set new passwords on existing staff accounts")
    args = parser.parse_args()
    target = "SQLite (local)" if settings.is_sqlite else "Postgres (DATABASE_URL)"

    create_tables()
    with Session(engine) as session:
        if args.rotate_passwords:
            users = session.exec(select(StaffUser)).all()
            passwords = _passwords([u.email for u in users])
            for u in users:
                u.password_hash = hash_password(passwords[u.email])
                session.add(u)
            session.commit()
            print(f"Rotated {len(users)} passwords in {target}.")
            _print(passwords)
            return
        passwords = _passwords([e for e, _, _ in DEMO_USERS])
        if not seed_demo_data(session, passwords):
            print(f"{target} already has staff accounts; nothing seeded. Use --rotate-passwords to change passwords.")
            return
        print(f"Seeded demo courses, inquiries and staff accounts into {target}.")
        _print(passwords)


if __name__ == "__main__":
    main()
