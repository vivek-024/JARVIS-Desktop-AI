"""Durable private notes, reminder inbox and separate OS credential storage."""

import re
import sqlite3
import time
import unicodedata
from contextlib import closing, contextmanager
from datetime import UTC, datetime

from .config import Settings


class UserError(Exception):
    """An actionable, non-sensitive message suitable for a local client."""


CREDENTIAL = re.compile(
    r"\b(?:pass[- ]?(?:words?|phrases?)|api[ _-]?keys?|secrets?|(?:access |auth )?tokens?|"
    r"private keys?|pins?|credentials?|security codes?)\b",
    re.I,
)
STORE_SECRET = re.compile(
    r"^(?:please\s+)?(?:remember|save|store)\s+(?:that\s+)?(?:my\s+)?"
    r"(?P<label>[^\r\n]{1,60}?\s+(?:password|passphrase|api key|pin|token))"
    r"(?:\s+is\s+|\s*[:=]\s*)(?P<value>[^\r\n]{1,1024})$",
    re.I,
)


def keychain():
    """Fail closed if a native, non-plaintext backend is unavailable."""
    try:
        import keyring

        key = keyring.get_keyring()
        candidates = getattr(key, "backends", [key])
        for candidate in candidates:
            if type(candidate).__module__ in {
                "keyring.backends.Windows",
                "keyring.backends.macOS",
                "keyring.backends.SecretService",
                "keyring.backends.kwallet",
            }:
                return candidate
    except Exception:
        pass
    raise UserError("No supported OS credential store is available. Nothing was saved.")


def credential(label: str, value: str | None = None, *, replace: bool = False) -> str:
    name = " ".join(label.casefold().split())
    if not 1 <= len(name) <= 128:
        raise UserError("Use a short, non-empty label.")
    backend = keychain()
    try:
        if value is not None:
            if not value:
                raise UserError("Empty values are not supported.")
            if not replace and backend.get_password("jarvis-desktop", name) is not None:
                raise UserError("Already saved. Use the local secret command to replace it.")
            backend.set_password("jarvis-desktop", name, value)
            return "Stored in the OS credential store, Sir."
        found = backend.get_password("jarvis-desktop", name)
    except UserError:
        raise
    except Exception as exc:
        raise UserError("Could not access the OS credential store.") from exc
    if found is None:
        raise UserError("No such local credential.")
    return found


def stamp(seconds: float | None):
    if seconds is not None:
        return datetime.fromtimestamp(seconds, UTC).isoformat()
    return None


def words(text: str) -> list[str]:
    return re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold())


class Memory:
    """Use short independent transactions. Plaintext never enters SQL statements."""

    def __init__(self, settings: Settings):
        self.box = settings.cipher()
        self.path = settings.data_dir / "memory.sqlite3"
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS memory (
                id INTEGER PRIMARY KEY AUTOINCREMENT, content BLOB NOT NULL,
                created REAL NOT NULL, due REAL, acknowledged REAL)""")
            db.execute("CREATE INDEX IF NOT EXISTS pending ON memory(acknowledged, due)")
            check = db.execute("SELECT content FROM memory LIMIT 1").fetchone()
            if check:
                self.box.decrypt(check[0])

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            db.row_factory = sqlite3.Row
            yield db

    def save(self, text: str, due: datetime | None = None) -> dict:
        if CREDENTIAL.search(text):
            raise UserError("Use the local secret command for credentials.")
        if due is not None and (due.tzinfo is None or due.timestamp() <= time.time()):
            raise UserError("Use a future reminder time with a UTC offset.")
        cipher = self.box.encrypt(text.encode())
        when = due.timestamp() if due else None
        with self.connection() as db:
            cursor = db.execute(
                "INSERT INTO memory(content,created,due) VALUES (?,?,?)",
                (cipher, time.time(), when),
            )
            return {"id": cursor.lastrowid, "due_at": stamp(when), "saved": True}

    def unpack(self, row) -> dict:
        return {
            "id": row["id"],
            "text": self.box.decrypt(row["content"]).decode(),
            "created_at": stamp(row["created"]),
            "due_at": stamp(row["due"]),
            "acknowledged_at": stamp(row["acknowledged"]),
        }

    def recall(self, query: str, limit: int = 5) -> dict:
        import heapq

        terms = set(words(query)) - {
            "a",
            "the",
            "my",
            "me",
            "is",
            "what",
            "about",
            "of",
            "do",
            "you",
            "know",
        }

        def matches(rows):
            for row in rows:
                entry = self.unpack(row)
                score = len(terms.intersection(words(entry["text"])))
                if score or not terms:
                    yield (score, entry["id"], entry)

        with self.connection() as db:
            rows = db.execute("SELECT * FROM memory ORDER BY id DESC")
            top = heapq.nlargest(limit, matches(rows))
        return {"memories": [item for _, _, item in top]}

    def due(self) -> list[dict]:
        with self.connection() as db:
            return [
                self.unpack(row)
                for row in db.execute(
                    "SELECT * FROM memory WHERE due<=? AND acknowledged IS NULL ORDER BY due LIMIT 50",
                    (time.time(),),
                )
            ]

    def ack(self, identifier: int) -> bool:
        now = time.time()
        with self.connection() as db:
            return bool(
                db.execute(
                    "UPDATE memory SET acknowledged=? WHERE id=? "
                    "AND due<=? AND acknowledged IS NULL",
                    (now, identifier, now),
                ).rowcount
            )

    def forget(self, identifier: int) -> bool:
        with self.connection() as db:
            return bool(db.execute("DELETE FROM memory WHERE id=?", (identifier,)).rowcount)
