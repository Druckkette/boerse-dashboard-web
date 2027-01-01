"""Detect newly published SEC accessions in the local submissions archive."""
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from app.data_sources.edgar_index import REPORT_FORMS, build_index, index_published, NY


from app.repositories import fundamentals, universes
from app.repositories.refresh_work import WorkRequest, enqueue
from app.repositories.settings import _read_json_setting, _write_json_setting


# 8-K reports frequently announce earnings but contain no structured
# companyfacts. The earnings calendar has its own event path; only forms that
# can contribute statement facts should enqueue a statement refresh here.
def parse_daily_index(content: str, tickers_by_cik: dict[str, list[str]]) -> list[WorkRequest]:
    now = datetime.now(UTC)
    if "CIK|Company Name|Form Type|Date Filed|File" not in content or not any(
            row.partition("|")[0].strip().isdigit() and row.count("|") == 4 for row in content.splitlines()):
        raise ValueError("Ungültiger SEC-Tagesindex.")
    found = {}
    for line in content.splitlines():
        parts = line.split("|")
        if len(parts) != 5 or parts[2] not in REPORT_FORMS or not parts[0].strip().isdigit():
            continue
        cik, _, form, filed, path = parts
        try:
            date.fromisoformat(filed)
        except ValueError:
            continue
        for ticker in tickers_by_cik.get(cik.strip().zfill(10), []):
            # An accession is a change trigger, not proof that a new quarter is present.
            revision = f"revision:{filed}:sec:{path.rsplit('/', 1)[-1]}"[:128]
            request = WorkRequest(ticker, "statements", revision, now, 25, {"filing": path, "form": form, "event_date": filed})
            if ticker not in found or revision > found[ticker].revision:
                found[ticker] = request
    return list(found.values())


def discover_filing_events(*, today: date | None = None) -> dict:
    now = datetime.now(UTC)
    today = today or now.astimezone(NY).date()
    state = _read_json_setting("report_filing_indexes") or {}
    previous = state.get("latest") or max(state.get("scanned", {}), default=(today - timedelta(days=7)).isoformat())
    since = min(today - timedelta(days=90), date.fromisoformat(previous) - timedelta(days=7))
    data = build_index(since.isoformat())
    universe = set(universes.list_universe_tickers(limit=None))
    if not universe:
        raise ValueError("Leeres Aktienuniversum.")
    mapping = data["mapping"]
    mapped = universe.intersection(mapping)
    if len(mapped) < len(universe) * .90:
        raise ValueError("Zu wenige eindeutige SEC-Zuordnungen.")
    known = set(state.get("accessions", []))
    seen = set()
    requests = []
    for ticker in sorted(mapped):
        cik = mapping[ticker]
        rows = data["reports"].get(cik, [])
        new = []
        for filed, form, accession, end in rows:
            seen.add(accession)
            if accession in known or (not state.get("versions") and filed <= previous):
                continue
            new.append((filed, accession, form, end))
        if new:
            filed, accession, form, end = max(new)
            payload = dict(filing=f"edgar/data/{int(cik)}/{accession}.txt", event_date=filed,
                           form=form, accessions=sorted(r[1] for r in new))
            periods = [r[3] for r in new if r[2].removesuffix("/A") != "6-K" and r[3]]
            if periods:
                payload.update(expected_period=max(periods), annual_target=any(
                    r[3] == max(periods) and r[2].removesuffix("/A") in {"10-K", "20-F", "40-F"} for r in new))
            # A correction can arrive late or have a smaller accession than
            # another filing on the same day. Order by archive observation.
            observed = datetime.fromisoformat(data["versions"][1]).astimezone(NY)
            revision = f"revision:{max(filed, observed.date().isoformat())}:sec:{observed:%H%M%S%f}:{accession}"
            requests.append(WorkRequest(ticker, "statements", revision,
                                        now, 25, payload))
    if requests:
        snapshots = fundamentals.get_latest_fundamentals_for_tickers([r.ticker for r in requests])
        requests = [replace(r, payload={**r.payload, "baseline_period":
                    snapshots[r.ticker].fiscal_period if r.ticker in snapshots else ""}) for r in requests]
    events = enqueue(requests) if requests else 0
    # Checkpoint only after the transactional queue write. Retries reuse identical revisions.
    expected = today - timedelta(days=1)
    while not index_published(expected, now):
        expected -= timedelta(days=1)
    fresh = all(now - datetime.fromisoformat(v) < timedelta(hours=36) for v in data["versions"])
    ok = fresh and data["latest"] >= expected.isoformat()
    result = dict(ok=ok, events=events, checked_at=now.isoformat(), latest=data["latest"],
                  expected=expected.isoformat(), versions=data["versions"], mapped=len(mapped),
                  universe=len(universe), ambiguous=sorted(universe.intersection(data["ambiguous"])),
                  reason_code="" if ok else "archive_stale")
    _write_json_setting("report_filing_indexes", {**result, "accessions": sorted(seen)},
                        description="Lokale SEC-Veröffentlichungen")
    return result
