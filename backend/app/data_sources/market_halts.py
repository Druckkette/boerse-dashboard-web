"""Diagnostic context only. A halt does not change universe membership."""
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

import requests

HALTS_URL = "https://www.nasdaqtrader.com/rss.aspx?feed=tradehalts"


def active_halts(content: bytes, tickers, close, now):
    channel = ElementTree.fromstring(content).find("channel")
    if channel is None or not channel.findtext("pubDate"):
        raise ValueError("Missing Nasdaq feed timestamp")
    published = parsedate_to_datetime(channel.findtext("pubDate"))
    if not published.tzinfo or not timedelta(minutes=-5) <= now - published <= timedelta(hours=2):
        raise ValueError("Stale Nasdaq feed")
    records = {}
    for item in channel.findall("item"):
        ticker = item.findtext("{*}IssueSymbol", "").strip().upper()
        if ticker not in tickers or item.findtext("{*}ResumptionDate", "").strip():
            continue
        day = item.findtext("{*}HaltDate", "").strip()
        clock = item.findtext("{*}HaltTime", "").strip()
        start = datetime.strptime(f"{day} {clock.split('.')[0]}", "%m/%d/%Y %H:%M:%S")
        start = start.replace(tzinfo=ZoneInfo("America/New_York"))
        if start < close and start <= now:
            records[ticker] = {"start": start.isoformat(), "code": item.findtext("{*}ReasonCode", "")}
    return {"as_of": published.isoformat(), "active": records}


def halt_diagnostics(tickers, close):
    try:
        response = requests.get(HALTS_URL, timeout=(3, 5))
        response.raise_for_status()
        return active_halts(response.content, tickers, close, datetime.now(UTC))
    except (requests.RequestException, ElementTree.ParseError, ValueError, TypeError, OverflowError):
        return {"status": "unavailable"}


def listing_diagnostics(tickers, session_day):
    """Only flag review candidates. Absence can also reflect a changed stock filter."""
    from app.data_sources.nasdaq_trader import fetch_us_common_stock_universe

    try:
        directory = fetch_us_common_stock_universe(timeout=4, minimum_as_of=session_day)
        missing = sorted(set(tickers).difference(directory.tickers))
        return {"as_of": directory.metadata["listing_date"],
                "listed_count": len(tickers) - len(missing), "review_symbols": missing}
    except (RuntimeError, ValueError, requests.RequestException, KeyError, TypeError):
        return {"status": "unavailable"}
