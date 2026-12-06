from datetime import datetime
from typing import Callable, List, Optional

from fastapi import Depends, FastAPI, HTTPException, Query, status

from database import ReminderDatabase
from models import (
    ReminderCreate,
    ReminderResponse,
    ReminderStatus,
    SnoozeRequest,
    StatusUpdateRequest,
    format_iso,
    parse_timestamp,
)
from notifier import notify_due_reminders
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Reminder Service", version="1.0.0")

db = ReminderDatabase()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Or restrict to your exact Google Sites / googleusercontent origins
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
@app.get("/")
def root() -> dict:
    return {"status": "ok", "service": "Reminder Service", "docs": "/docs"}
def get_clock() -> Callable[[], datetime]:
    return datetime.now


def get_db() -> ReminderDatabase:
    return db


def _resolve_current_time(
    current_time: Optional[str],
    clock: Callable[[], datetime],
) -> datetime:
    ref = clock()
    if current_time is None:
        return ref
    try:
        return parse_timestamp(current_time, reference_time=ref)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@app.post("/reminders", response_model=ReminderResponse, status_code=status.HTTP_201_CREATED)
def create_reminder(
    payload: ReminderCreate,
    storage: ReminderDatabase = Depends(get_db),
    clock: Callable[[], datetime] = Depends(get_clock),
) -> ReminderResponse:
    # Re-parse with clock reference so HH:MM:SS inputs anchor cleanly to the active clock date
    try:
        normalized_remind_at = format_iso(parse_timestamp(payload.remind_at, reference_time=clock()))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    return storage.create_reminder(
        title=payload.title,
        remind_at=normalized_remind_at,
        now=clock(),
    )


@app.get("/reminders/due", response_model=List[ReminderResponse])
def get_due_reminders(
    current_time: Optional[str] = Query(
        default=None,
        description="Optional ISO-8601 timestamp or HH:MM:SS for deterministic evaluation.",
    ),
    notify: bool = Query(
        default=False,
        description="Whether to attempt desktop notifications for due reminders.",
    ),
    storage: ReminderDatabase = Depends(get_db),
    clock: Callable[[], datetime] = Depends(get_clock),
) -> List[ReminderResponse]:
    effective_now = _resolve_current_time(current_time, clock)
    due_items = storage.get_due_reminders(current_time=effective_now)
    if notify and due_items:
        notify_due_reminders(due_items)
    return due_items


@app.post("/reminders/{reminder_id}/snooze", response_model=ReminderResponse)
def snooze_reminder(
    reminder_id: str,
    payload: SnoozeRequest,
    storage: ReminderDatabase = Depends(get_db),
) -> ReminderResponse:
    updated = storage.snooze_reminder(reminder_id=reminder_id, minutes=payload.minutes)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Reminder '{reminder_id}' not found.",
        )
    return updated


@app.post("/reminders/{reminder_id}/status", response_model=ReminderResponse)
def update_reminder_status(
    reminder_id: str,
    payload: StatusUpdateRequest,
    storage: ReminderDatabase = Depends(get_db),
) -> ReminderResponse:
    updated = storage.update_status(reminder_id=reminder_id, status=payload.status)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Reminder '{reminder_id}' not found.",
        )
    return updated


@app.get("/reminders", response_model=List[ReminderResponse])
def list_reminders(
    status_filter: Optional[ReminderStatus] = Query(default=None, alias="status"),
    due: Optional[bool] = Query(default=None),
    current_time: Optional[str] = Query(default=None),
    storage: ReminderDatabase = Depends(get_db),
    clock: Callable[[], datetime] = Depends(get_clock),
) -> List[ReminderResponse]:
    effective_now = _resolve_current_time(current_time, clock)
    return storage.list_reminders(
        status=status_filter,
        due=due,
        current_time=effective_now,
        )
