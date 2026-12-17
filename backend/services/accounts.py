"""Local credentials and revocable, opaque API sessions."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from threading import BoundedSemaphore

from models.contracts import Principal

SESSION_SECONDS = 8 * 3600
_hash_slots = BoundedSemaphore(2)


def _derive(password: str, salt: bytes) -> bytes:
    with _hash_slots:
        return hashlib.scrypt(password.encode(), salt=salt, n=32768, r=8, p=3, maxmem=64 << 20)


def _digest(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


class AccountStore:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS accounts (
                    username TEXT PRIMARY KEY, salt BLOB NOT NULL, verifier BLOB NOT NULL,
                    admin INTEGER NOT NULL, categories TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    digest BLOB PRIMARY KEY, username TEXT NOT NULL, expires INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS session_user ON sessions(username);
            """)

    def save(self, user: Principal, password: str) -> None:
        if not 12 <= len(password) <= 256:
            raise ValueError("Use a password of 12 to 256 characters.")
        salt = secrets.token_bytes(16)
        verifier = _derive(password, salt)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                "INSERT OR REPLACE INTO accounts VALUES (?, ?, ?, ?, ?)",
                (user.username, salt, verifier, user.admin, json.dumps(sorted(user.categories))),
            )
            db.execute("DELETE FROM sessions WHERE username=?", (user.username,))

    def remove(self, username: str) -> None:
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DELETE FROM accounts WHERE username=?", (username,))
            db.execute("DELETE FROM sessions WHERE username=?", (username,))

    def login(self, username: str, password: str) -> str | None:
        with closing(sqlite3.connect(self.path)) as db, db:
            row = db.execute(
                "SELECT salt, verifier FROM accounts WHERE username=?", (username,)
            ).fetchone()
            candidate = _derive(password, row[0] if row else bytes(16))
            if not row or not hmac.compare_digest(row[1], candidate):
                return None
            token = secrets.token_urlsafe(32)
            now = int(time.time())
            db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
            # Recheck credentials in the write transaction in case of a concurrent reset.
            added = db.execute(
                """
                INSERT INTO sessions SELECT ?, username, ? FROM accounts
                WHERE username=? AND verifier=?
            """,
                (_digest(token), now + SESSION_SECONDS, username, candidate),
            )
            return token if added.rowcount else None

    def resolve(self, token: str) -> Principal | None:
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                """
                SELECT username, admin, categories FROM sessions JOIN accounts USING(username)
                WHERE digest=? AND expires>?
            """,
                (_digest(token), int(time.time())),
            ).fetchone()
        if row:
            return Principal(username=row[0], admin=bool(row[1]), categories=json.loads(row[2]))
        return None

    def logout(self, token: str) -> None:
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DELETE FROM sessions WHERE digest=?", (_digest(token),))
