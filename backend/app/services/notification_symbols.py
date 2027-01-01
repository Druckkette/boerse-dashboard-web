"""Select one local notification image from structured alert data."""

import logging
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger(__name__)
ICON_DIRECTORY = Path(__file__).resolve().parents[1] / "notification_icons"
# Match the most important subject of a combined notification; warnings must
# never acquire a positive image just because a recovery shares the message.
SYMBOLS = ("stop", "stop_ongoing", "atr", "warning", "recovery", "summary", "info")


def notification_symbol(alerts: list[dict]) -> str:
    candidates = set()
    for alert in alerts:
        kind = alert.get("kind")
        if kind == "stop":
            candidates.add("stop_ongoing" if alert.get("reason") == "stop_ongoing" else "stop")
        elif kind == "atr":
            candidates.add("atr")
        elif kind in {"summary", "stock_signal_summary"}:
            candidates.add("summary")
        elif kind == "stock_signal":
            for event in alert.get("events") or []:
                if event.get("tone") == "warning" or event.get("event_type") in {
                    "ma_break", "ma_worsening",
                }:
                    candidates.add("warning")
                elif event.get("tone") == "good" or event.get("event_type") == "ma_recovery":
                    candidates.add("recovery")
        elif kind in {"price_below", "rs_below", "data"}:
            candidates.add("warning")
    return next((symbol for symbol in SYMBOLS if symbol in candidates), "info")


@lru_cache(maxsize=len(SYMBOLS))
def symbol_attachment(symbol: str) -> bytes | None:
    """Images are optional: a missing asset must not prevent a text alert."""
    symbol = symbol if symbol in SYMBOLS else "info"
    try:
        return (ICON_DIRECTORY / f"{symbol}.png").read_bytes()
    except OSError:
        logger.warning("Notification image unavailable: %s; sending text only", symbol)
        return None
