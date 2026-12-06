import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterator, List, Optional

from models import ReminderResponse, ReminderStatus, format_iso

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "reminders.db"


class ReminderDatabase:
    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH) -> None:
        self.db_path = str(db_path)
        self._init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS reminders (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    remind_at TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('waiting', 'completed', 'dismissed')),
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_reminders_due ON reminders (status, remind_at)"
            )

    @staticmethod
    def _row_to_model(row: sqlite3.Row) -> ReminderResponse:
        return ReminderResponse(
            id=row["id"],
            title=row["title"],
            remind_at=row["remind_at"],
            status=ReminderStatus(row["status"]),
            created_at=row["created_at"],
        )

    def create_reminder(
        self,
        title: str,
        remind_at: str,
        now: Optional[datetime] = None,
    ) -> ReminderResponse:
        reminder_id = str(uuid.uuid4())
        created_at = format_iso(now or datetime.now())
        status = ReminderStatus.WAITING.value

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO reminders (id, title, remind_at, status, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (reminder_id, title, remind_at, status, created_at),
            )
            row = conn.execute(
                "SELECT id, title, remind_at, status, created_at FROM reminders WHERE id = ?",
                (reminder_id,),
            ).fetchone()

        return self._row_to_model(row)

    def get_reminder(self, reminder_id: str) -> Optional[ReminderResponse]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, title, remind_at, status, created_at FROM reminders WHERE id = ?",
                (reminder_id,),
            ).fetchone()
        return self._row_to_model(row) if row else None

    def list_reminders(
        self,
        status: Optional[ReminderStatus] = None,
        due: Optional[bool] = None,
        current_time: Optional[datetime] = None,
    ) -> List[ReminderResponse]:
        now_str = format_iso(current_time or datetime.now())
        clauses: List[str] = []
        params: List[str] = []

        if status is not None:
            clauses.append("status = ?")
            params.append(status.value)

        if due is True:
            clauses.append("remind_at <= ? AND status NOT IN ('completed', 'dismissed')")
            params.append(now_str)
        elif due is False:
            clauses.append("(remind_at > ? OR status IN ('completed', 'dismissed'))")
            params.append(now_str)

        query = "SELECT id, title, remind_at, status, created_at FROM reminders"
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY remind_at ASC, created_at ASC"

        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()

        return [self._row_to_model(r) for r in rows]

    def get_due_reminders(self, current_time: Optional[datetime] = None) -> List[ReminderResponse]:
        now_str = format_iso(current_time or datetime.now())
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, title, remind_at, status, created_at
                FROM reminders
                WHERE remind_at <= ?
                  AND status NOT IN ('completed', 'dismissed')
                ORDER BY remind_at ASC, created_at ASC
                """,
                (now_str,),
            ).fetchall()

        return [self._row_to_model(r) for r in rows]

    def snooze_reminder(self, reminder_id: str, minutes: int) -> Optional[ReminderResponse]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, title, remind_at, status, created_at FROM reminders WHERE id = ?",
                (reminder_id,),
            ).fetchone()
            if row is None:
                return None

            current_remind_at = datetime.fromisoformat(row["remind_at"])
            new_remind_at_str = format_iso(current_remind_at + timedelta(minutes=minutes))
            new_status = ReminderStatus.WAITING.value

            conn.execute(
                """
                UPDATE reminders
                SET remind_at = ?, status = ?
                WHERE id = ?
                """,
                (new_remind_at_str, new_status, reminder_id),
            )
            updated = conn.execute(
                "SELECT id, title, remind_at, status, created_at FROM reminders WHERE id = ?",
                (reminder_id,),
            ).fetchone()

        return self._row_to_model(updated)

    def update_status(
        self,
        reminder_id: str,
        status: ReminderStatus,
    ) -> Optional[ReminderResponse]:
        with self._connect() as conn:
            cursor = conn.execute(
                "UPDATE reminders SET status = ? WHERE id = ?",
                (status.value, reminder_id),
            )
            if cursor.rowcount == 0:
                return None

            row = conn.execute(
                "SELECT id, title, remind_at, status, created_at FROM reminders WHERE id = ?",
                (reminder_id,),
            ).fetchone()

        return self._row_to_model(row)
