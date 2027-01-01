"""One Berlin schedule for Celery and the per-account polling loop."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

WINDOWS = {
    "after_close": (22, 40, "1-5"),
    "next_morning": (6, 15, "2-6"),
}
RETRIES = 2
RETRY_DELAY = timedelta(minutes=15)


def latest_window(now: datetime) -> datetime:
    local = now.astimezone(ZoneInfo("Europe/Berlin"))
    for offset in range(7):
        day = local - timedelta(days=offset)
        for hour, minute, weekdays in WINDOWS.values():
            first, last = map(int, weekdays.split("-"))
            start = day.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if first <= day.isoweekday() <= last and start <= local:
                return start
    raise RuntimeError("Kein Archivzeitpunkt festgelegt.")
