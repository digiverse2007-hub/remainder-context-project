import logging
from typing import Optional

logger = logging.getLogger(__name__)


def send_reminder_notification(
    title: str,
    remind_at: str,
    app_name: str = "Reminder Service",
    timeout: int = 5,
) -> bool:
    """Send a desktop notification via plyer without crashing headless/container hosts."""
    try:
        from plyer import notification

        notification.notify(
            title=app_name,
            message=f"{title} (Scheduled: {remind_at})",
            app_name=app_name,
            timeout=timeout,
        )
        return True
    except Exception as exc:
        logger.warning("Desktop notification skipped/unavailable: %s", exc)
        return False


def notify_due_reminders(reminders: list) -> int:
    """Dispatch notifications for a list of due reminders; returns count attempted."""
    sent = 0
    for item in reminders:
        title = getattr(item, "title", str(item))
        remind_at = getattr(item, "remind_at", "")
        if send_reminder_notification(title=title, remind_at=remind_at):
            sent += 1
    return sent
