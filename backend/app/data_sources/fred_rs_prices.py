"""Worker-side inputs for the copied Fred scorer, separate from shared OHLC.

Nasdaq eligibility and sector/industry filtering follow Fred's rs_data.py and
rs_ranking.py (Apache-2.0; app/vendor/fred_rs/NOTICE). Transport, atomic local
caching and coverage checks are dashboard additions.
"""
from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from dataclasses import dataclass
import gzip
import json
import logging
import os
from pathlib import Path
import re
import tempfile

import pandas as pd
import requests
import yfinance as yf

from app.data_sources.yfinance_client import _normalize_download_frame
from app.domain.stocks.relative_strength import ClosePoint

logger = logging.getLogger(__name__)
CACHE_DIR = Path('/app/.cache/relative-strength-fred')
UNKNOWN = ('unknown', 'n/a', 'Unknown', 'N/A', None, '')


@dataclass(frozen=True)
class FredPriceSnapshot:
    series: dict[str, list[ClosePoint]]
    metadata: dict


def parse_listed_symbols(content: str) -> list[str]:
    """Fred's exact symbol/ETF/test-issue criteria; do not use our narrower universe."""
    symbols = []
    for line in content.splitlines()[1:]:
        values = line.split('|')
        if len(values) > 7:
            symbol = values[1].strip()
            if re.fullmatch(r'[A-Z]+', symbol) and values[5].strip() == 'N' and values[7].strip() == 'N':
                symbols.append(symbol)
    return list(dict.fromkeys(symbols))


def eligible_profile(info: dict) -> bool:
    return not (info.get('sector') in UNKNOWN and info.get('industry') in UNKNOWN)


def _write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + '.', dir=path.parent)
    os.close(fd)
    try:
        with gzip.open(temporary, 'wt', encoding='utf-8') as out:
            json.dump(value, out, separators=(',', ':'))
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _read_json(path: Path) -> dict:
    with gzip.open(path, 'rt', encoding='utf-8') as source:
        return json.load(source)


def _profiles(cache_dir: Path) -> dict:
    # Retain the existing local catalog, including the initial imported seed.
    # New symbols are enriched directly from Yahoo below. Never refresh this
    # catalog from Fred: neither his ratings nor his publication is an input.
    path = cache_dir / 'profiles.json.gz'
    return _read_json(path) if path.exists() else {}


def load_fred_price_snapshot(as_of: date, *, cache_dir: Path = CACHE_DIR, force: bool = False) -> FredPriceSnapshot:
    path = cache_dir / f'prices-{as_of.isoformat()}.json.gz'
    if path.exists() and not force and datetime.now(UTC).timestamp() - path.stat().st_mtime < 6 * 3600:
        value = _read_json(path)
        if value.get('metadata', {}).get('price_basis') == 'yahoo_auto_adjust_true':
            return FredPriceSnapshot(
                {t: [ClosePoint(date.fromisoformat(day), close) for day, close in rows]
                 for t, rows in value['series'].items()}, value['metadata'],
            )

    profiles = _profiles(cache_dir)
    response = requests.get('https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqtraded.txt', timeout=30)
    response.raise_for_status()
    listed = parse_listed_symbols(response.text)
    if len(listed) < 4000:
        raise RuntimeError('Nasdaq lieferte kein vollständiges Fred-Vergleichsuniversum.')
    # Keep the scorer's existing eligibility rules; obtain missing profiles ourselves.
    profiles_changed = False
    for symbol in listed:
        if symbol not in profiles:
            profiles_changed = True
            try:
                profiles[symbol] = {'info': yf.Ticker(symbol).get_info()}
            except Exception:
                # Retry transient provider failures on the next refresh.
                logger.warning('RS profile unavailable: %s', symbol)
    if profiles_changed:
        _write_json(cache_dir / 'profiles.json.gz', profiles)
    eligible = [t for t in listed if eligible_profile(profiles.get(t, {}).get('info', {}))]
    requested = list(dict.fromkeys(['SPY', *eligible]))
    series = {}
    end = as_of + timedelta(days=1)
    start = end - timedelta(days=548)
    for offset in range(0, len(requested), 100):
        batch = requested[offset:offset + 100]
        frame = yf.download(batch, start=start.isoformat(), end=end.isoformat(),
                            auto_adjust=True, progress=False, threads=2, ignore_tz=True, timeout=15)
        for ticker in batch:
            normalized = _normalize_download_frame(frame, ticker)
            if not isinstance(normalized, pd.DataFrame) or 'Close' not in normalized:
                continue
            close = pd.to_numeric(normalized['Close'], errors='coerce').dropna()
            points = [ClosePoint(pd.Timestamp(stamp).date(), float(value)) for stamp, value in close.items()
                      if pd.Timestamp(stamp).date() <= as_of]
            if points:
                series[ticker] = points
        logger.info('Fred RS fresh prices: %s/%s symbols, %s series loaded', min(offset + 100, len(requested)), len(requested), len(series))
    failed = sorted(set(requested) - set(series))
    if len(series) < max(4000, len(requested) * .98):
        raise RuntimeError(f'Fred-RS-Kursabruf unvollständig: {len(series)}/{len(requested)}. Kein Snapshot veröffentlicht.')
    if 'SPY' not in series or series['SPY'][-1].date != as_of:
        raise RuntimeError('Kein aktueller abgeschlossener SPY-Kurs für Fred-RS.')
    metadata = dict(as_of=as_of.isoformat(), fetched_at=datetime.now(UTC).isoformat(),
                    price_basis='yahoo_auto_adjust_true', listed_count=len(listed),
                    eligible_count=len(eligible), requested_count=len(requested), loaded_count=len(series),
                    failed_symbols=failed, profile_source='local_profile_cache_yahoo_get_info')
    _write_json(path, {'metadata': metadata, 'series': {
        t: [[p.date.isoformat(), p.close] for p in rows] for t, rows in series.items()
    }})
    return FredPriceSnapshot(series, metadata)
