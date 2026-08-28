"""SQLite storage for users, reminders, and alarms."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Iterator, Literal
from zoneinfo import ZoneInfo

from eyob_call.config import DB_PATH, load_settings

Kind = Literal["reminder", "alarm"]


@dataclass
class Reminder:
    id: int
    chat_id: int
    kind: Kind
    title: str
    fire_at: datetime
    repeat_seconds: int | None
    active: bool


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def db() -> Iterator[sqlite3.Connection]:
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                chat_id INTEGER PRIMARY KEY,
                timezone TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER NOT NULL,
                kind TEXT NOT NULL CHECK (kind IN ('reminder', 'alarm')),
                title TEXT NOT NULL,
                fire_at TEXT NOT NULL,
                repeat_seconds INTEGER,
                active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                FOREIGN KEY (chat_id) REFERENCES users(chat_id)
            );
            """
        )


def ensure_user(chat_id: int, timezone: str | None = None) -> str:
    settings = load_settings()
    tz = timezone or settings.default_timezone
    with db() as conn:
        row = conn.execute(
            "SELECT timezone FROM users WHERE chat_id = ?", (chat_id,)
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO users (chat_id, timezone, created_at) VALUES (?, ?, ?)",
                (chat_id, tz, datetime.utcnow().isoformat()),
            )
            return tz
        return str(row["timezone"])


def set_timezone(chat_id: int, timezone: str) -> None:
    ZoneInfo(timezone)  # validates the name
    ensure_user(chat_id, timezone)
    with db() as conn:
        conn.execute(
            "UPDATE users SET timezone = ? WHERE chat_id = ?",
            (timezone, chat_id),
        )


def get_timezone(chat_id: int) -> str:
    return ensure_user(chat_id)


def add_reminder(
    chat_id: int,
    kind: Kind,
    title: str,
    fire_at: datetime,
    repeat_seconds: int | None = None,
) -> Reminder:
    ensure_user(chat_id)
    if fire_at.tzinfo is None:
        fire_at = fire_at.replace(tzinfo=ZoneInfo(get_timezone(chat_id)))
    with db() as conn:
        cur = conn.execute(
            """
            INSERT INTO reminders
                (chat_id, kind, title, fire_at, repeat_seconds, active, created_at)
            VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            (
                chat_id,
                kind,
                title.strip(),
                fire_at.astimezone(ZoneInfo("UTC")).isoformat(),
                repeat_seconds,
                datetime.utcnow().isoformat(),
            ),
        )
        reminder_id = int(cur.lastrowid)
    return get_reminder(reminder_id)


def get_reminder(reminder_id: int) -> Reminder:
    with db() as conn:
        row = conn.execute(
            "SELECT * FROM reminders WHERE id = ?", (reminder_id,)
        ).fetchone()
    if row is None:
        raise KeyError(f"No reminder with id {reminder_id}")
    return _row_to_reminder(row)


def list_active(chat_id: int) -> list[Reminder]:
    with db() as conn:
        rows = conn.execute(
            """
            SELECT * FROM reminders
            WHERE chat_id = ? AND active = 1
            ORDER BY fire_at
            """,
            (chat_id,),
        ).fetchall()
    return [_row_to_reminder(r) for r in rows]


def list_due_or_upcoming() -> list[Reminder]:
    """All active items — used to restore jobs after a restart."""
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM reminders WHERE active = 1 ORDER BY fire_at"
        ).fetchall()
    return [_row_to_reminder(r) for r in rows]


def deactivate(reminder_id: int, chat_id: int) -> bool:
    with db() as conn:
        cur = conn.execute(
            "UPDATE reminders SET active = 0 WHERE id = ? AND chat_id = ? AND active = 1",
            (reminder_id, chat_id),
        )
        return cur.rowcount > 0


def reschedule(reminder_id: int, fire_at: datetime) -> Reminder:
    with db() as conn:
        conn.execute(
            "UPDATE reminders SET fire_at = ?, active = 1 WHERE id = ?",
            (fire_at.astimezone(ZoneInfo("UTC")).isoformat(), reminder_id),
        )
    return get_reminder(reminder_id)


def _row_to_reminder(row: sqlite3.Row) -> Reminder:
    fire_at = datetime.fromisoformat(row["fire_at"])
    if fire_at.tzinfo is None:
        fire_at = fire_at.replace(tzinfo=ZoneInfo("UTC"))
    return Reminder(
        id=int(row["id"]),
        chat_id=int(row["chat_id"]),
        kind=row["kind"],
        title=str(row["title"]),
        fire_at=fire_at,
        repeat_seconds=row["repeat_seconds"],
        active=bool(row["active"]),
    )
