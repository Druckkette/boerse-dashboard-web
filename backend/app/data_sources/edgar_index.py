"""Local EDGAR filing index and issuer map, shared by all backend processes."""
import fcntl
import json
import os
import re
import tempfile
import zipfile
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from app.data_sources import sec_companyfacts_cache as facts, sec_submissions_cache as submissions

FORMS = {"10-Q", "10-K", "6-K", "20-F", "40-F"}
REPORT_FORMS = FORMS | {f + "/A" for f in FORMS}
NY = ZoneInfo("America/New_York")


@lru_cache(maxsize=12)
def holidays(year):
    from pandas.tseries.holiday import USFederalHolidayCalendar
    days = USFederalHolidayCalendar().holidays(f"{year}-01-01", f"{year}-12-31")
    # Special closures announced by EDGAR separately from the annual calendar.
    return {d.date() for d in days} | {date(2025, 1, 9), date(2025, 12, 24),
        date(2025, 12, 26), date(2026, 12, 24)}


def index_published(day, now=None):
    local = (now or datetime.now(UTC)).astimezone(NY)
    return (day.weekday() < 5 and day not in holidays(day.year)
            and day < local.date() and (day < local.date() - timedelta(days=1) or local.hour >= 4))


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        try:
            json.dump(data, f, separators=(",", ":"), allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
            os.replace(f.name, path)
        finally:
            Path(f.name).unlink(missing_ok=True)


@lru_cache(maxsize=3)
def _load(path, inode, modified):
    return json.loads(path.read_text())


def read(name="issuers"):
    path = submissions.cache_dir() / (name + ".json")
    try:
        stat = path.stat()
        return _load(path, stat.st_ino, stat.st_mtime_ns)
    except (OSError, ValueError):
        return {}


def build_index(since):
    root = submissions.cache_dir()
    root.mkdir(exist_ok=True, parents=True)
    with (root / "issuer.lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        cf, su = facts.bulk_status(), submissions.bulk_status()
        if not all(s.get("available") and s.get("fetched_at") for s in (cf, su)):
            raise ValueError("SEC-Archive fehlen oder haben keinen Zeitstempel.")
        signature = [cf["fetched_at"], su["fetched_at"]]
        old = read()
        if old.get("versions") == signature and old.get("since", "") <= since:
            return old
        with zipfile.ZipFile(facts._paths()[0]) as z:
            names = set(z.namelist())
        issuers, latest, reports = defaultdict(set), "", {}
        with zipfile.ZipFile(submissions._paths()[0]) as z:
            for name in z.namelist():
                if not re.fullmatch(r"CIK\d{10}\.json", name):
                    continue
                raw = z.read(name)
                if name not in names and b'"tickers":[]' in raw:
                    continue
                company = json.loads(raw)
                tickers = company.get("tickers") or []
                if not tickers:
                    continue
                cik = name[3:13]
                if str(company["cik"]).zfill(10) != cik:
                    raise ValueError("SEC-Archiv enthält widersprüchliche CIK.")
                for ticker in tickers:
                    issuers[ticker.upper()].add(cik)
                recent = company["filings"]["recent"]
                rows = []
                for day, form, accession, end in zip(*(recent[k] for k in
                        ("filingDate", "form", "accessionNumber", "reportDate")), strict=True):
                    if day < since:
                        continue
                    if day > latest:
                        if date.fromisoformat(day) > datetime.now(NY).date():
                            raise ValueError("SEC-Archiv enthält zukünftige Veröffentlichungen.")
                        latest = day
                    if form in REPORT_FORMS:
                        date.fromisoformat(day)
                        if not re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession):
                            raise ValueError("Ungültige SEC-Veröffentlichungsnummer.")
                        if end:
                            date.fromisoformat(end)
                        rows.append([day, form, accession, end])
                if rows:
                    reports[cik] = rows
        mapping = {t: next(iter(c)) for t, c in issuers.items() if len(c) == 1}
        if len(mapping) < max(1000, len(old.get("mapping", {})) * .9) or not latest or latest < old.get("latest", ""):
            raise ValueError("SEC-Index unvollständig oder rückläufig. Vorheriger Index bleibt erhalten.")
        if signature != [facts.bulk_status().get("fetched_at"), submissions.bulk_status().get("fetched_at")]:
            raise RuntimeError("SEC-Archive wurden während der Prüfung gewechselt.")
        data = dict(mapping=mapping, reports=reports, versions=signature, latest=latest, since=since,
                    ambiguous=sorted(t for t, c in issuers.items() if len(c) > 1))
        save(root / "issuers.json", data)
        return data


def ticker_map(fetch=None, ticker=None):
    """Use a separate, validated SEC directory for gaps / ambiguous assignments."""
    local = read().get("mapping", {})
    if ticker and ticker in local:
        return local
    cached = read("directory")
    today = datetime.now(NY).date().isoformat()
    if ticker and ticker in read().get("ambiguous", []):
        return local
    if fetch and (ticker or not local) and cached.get("day") != today:
        root = submissions.cache_dir()
        root.mkdir(exist_ok=True, parents=True)
        with (root / "directory.lock").open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            cached = read("directory")
            if cached.get("day") != today:
                values = fetch()
                if len(values) < 1000:
                    raise ValueError("Unvollständiges SEC-Tickerverzeichnis.")
                cached = dict(day=today, mapping=values)
                save(root / "directory.json", cached)
    if cached.get("day") != today:
        return local
    ambiguous = set(read().get("ambiguous", []))
    return {**{k:v for k,v in cached.get("mapping", {}).items() if k not in ambiguous}, **local}
