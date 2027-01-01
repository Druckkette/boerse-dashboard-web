"""Refresh cadence for published 13F filings, independent of market hours."""
from datetime import UTC, datetime, timedelta


def refresh_interval(now: datetime | None = None) -> timedelta:
    now = now or datetime.now(UTC)
    # Filing season: the first three weeks of each regular deadline month.
    hours = 1 if now.month in {2, 5, 8, 11} and now.day <= 23 else 4
    return timedelta(hours=hours)
