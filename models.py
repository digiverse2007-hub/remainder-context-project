from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ReminderStatus(str, Enum):
    WAITING = "waiting"
    COMPLETED = "completed"
    DISMISSED = "dismissed"


def parse_timestamp(value: str, reference_time: Optional[datetime] = None) -> datetime:
    """Parse an ISO-8601 datetime string or HH:MM[:SS] time string into a naive datetime.

    Time-only strings (e.g. '14:30:00' or '14:30') are anchored to the reference
    date (defaulting to the current local time). Timezone-aware ISO strings are
    converted to local time and normalized to naive datetime so ISO-8601 string
    comparisons remain consistent.
    """
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Timestamp must be a non-empty string.")

    raw = value.strip()
    ref = reference_time or datetime.now()

    # Handle time-only input: HH:MM or HH:MM:SS
    parts = raw.split(":")
    if "T" not in raw and " " not in raw and "-" not in raw and len(parts) in (2, 3):
        try:
            hour = int(parts[0])
            minute = int(parts[1])
            second = int(parts[2]) if len(parts) == 3 else 0
            return ref.replace(hour=hour, minute=minute, second=second, microsecond=0)
        except ValueError as exc:
            raise ValueError(f"Invalid time format: '{value}'. Use HH:MM or HH:MM:SS.") from exc

    # Reject date-only strings (YYYY-MM-DD) without a time component
    if len(raw) == 10 and raw.count("-") == 2:
        raise ValueError(
            f"Date-only value '{value}' is missing a time component. "
            "Use ISO-8601 format YYYY-MM-DDTHH:MM:SS or HH:MM:SS."
        )

    try:
        dt = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError(
            f"Invalid timestamp '{value}'. Expected ISO-8601 datetime (YYYY-MM-DDTHH:MM:SS) "
            "or time (HH:MM:SS)."
        ) from exc

    if dt.tzinfo is not None:
        dt = dt.astimezone().replace(tzinfo=None)

    return dt.replace(microsecond=0)


def format_iso(dt: datetime) -> str:
    """Format a datetime consistently as YYYY-MM-DDTHH:MM:SS."""
    return dt.replace(microsecond=0).isoformat()


class ReminderCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    remind_at: str = Field(...)

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Title must not be blank or whitespace-only.")
        return cleaned

    @field_validator("remind_at")
    @classmethod
    def validate_remind_at(cls, v: str) -> str:
        parsed = parse_timestamp(v)
        return format_iso(parsed)


class SnoozeRequest(BaseModel):
    minutes: int = Field(..., gt=0, description="Number of minutes to snooze (must be > 0)")


class StatusUpdateRequest(BaseModel):
    status: ReminderStatus


class ReminderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    remind_at: str
    status: ReminderStatus
    created_at: str
