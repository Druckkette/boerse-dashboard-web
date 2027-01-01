"""Runs only against the disposable Postgres database created by CI."""
import os
from datetime import date
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.db.models import Instrument, RsRating
from app.repositories import prices, stock_assessments
from app.schemas import StockScreeningFilters
from app.domain.stocks.relative_strength import RS_PRICE_BASIS_VERSION


@pytest.fixture(autouse=True)
def independent_snapshot_dates_in_disposable_database():
    # Snapshot dates are global per source; one test's newer publication must
    # not suppress another test's deliberately older fixture.
    url = os.environ.get('TEST_POSTGRES_URL')
    if url:
        assert make_url(url).database == 'audit_tests'
        engine=create_engine(url)
        with engine.begin() as db:
            db.execute(text('TRUNCATE app_settings, stock_assessment_snapshots, instruments CASCADE'))
        engine.dispose()


@pytest.mark.skipif(not os.environ.get("TEST_POSTGRES_URL"), reason="Disposable Postgres not configured")
def test_fred_snapshot_replacement_is_atomic_and_removes_obsolete_members(monkeypatch):
    from app.repositories import relative_strength as rs
    url = os.environ['TEST_POSTGRES_URL']
    assert make_url(url).database == 'audit_tests'
    engine=create_engine(url)
    sessions=sessionmaker(bind=engine)
    monkeypatch.setattr(rs,'SessionLocal',sessions)
    prefix='TEST_'+uuid4().hex[:10].upper()
    day=date(2026,11,16)
    def row(ticker,rating,source='computed'):
        return rs.RsRatingWrite(prefix+ticker,day,rating,float(rating),float(rating),'fred_rs',source,2,{'price_basis_version':RS_PRICE_BASIS_VERSION})
    rs.upsert_rs_ratings([row('A',70),row('B',50),row('B',40,'csv_latest')])
    rs.upsert_rs_ratings([row('A',80)],replace_computed_snapshot=True)
    with sessions() as db:
        values={(t,s):v for t,s,v in db.execute(select(Instrument.ticker,RsRating.source,RsRating.rating).join(RsRating,RsRating.instrument_id==Instrument.id).where(Instrument.ticker.in_([prefix+'A',prefix+'B'])))}
    assert values=={(prefix+'A','computed'):80,(prefix+'B','csv_latest'):40}
    with pytest.raises(ValueError):
        rs.upsert_rs_ratings([row('A',90),row('B',60,'csv_latest')],replace_computed_snapshot=True)
    with sessions() as db:
        assert db.scalar(select(RsRating.rating).join(Instrument).where(Instrument.ticker==prefix+'A',RsRating.source=='computed'))==80
    engine.dispose()


@pytest.mark.skipif(not os.environ.get("TEST_POSTGRES_URL"), reason="Disposable Postgres not configured")
def test_rs_model_change_invalidates_screening_even_with_a_newer_obsolete_snapshot(monkeypatch):
    url = os.environ["TEST_POSTGRES_URL"]
    assert make_url(url).database == "audit_tests"
    engine = create_engine(url)
    sessions = sessionmaker(bind=engine)
    monkeypatch.setattr(prices, "SessionLocal", sessions)
    monkeypatch.setattr(stock_assessments, "SessionLocal", sessions)
    ticker = "TEST_" + uuid4().hex[:12].upper()
    prices.upsert_price_bars(ticker, [prices.PriceBarWrite(date(2026, 11, 13), 100, 102, 99, 101, 101, 1000)])
    with sessions() as db:
        instrument = db.scalar(select(Instrument).where(Instrument.ticker == ticker))
        old = RsRating(instrument_id=instrument.id, date=date(2026, 11, 16), source="computed", rating=10,
                       metadata_json={"price_basis_version": RS_PRICE_BASIS_VERSION - 1})
        current = RsRating(instrument_id=instrument.id, date=date(2026, 11, 13), source="computed", rating=70,
                           metadata_json={"price_basis_version": RS_PRICE_BASIS_VERSION})
        db.add_all([old, current])
        db.commit()
        first = stock_assessments.input_revisions([ticker])[ticker]
        old.rating = 20
        db.commit()
        assert stock_assessments.input_revisions([ticker])[ticker] == first
        current.rating = 80
        db.commit()
        assert stock_assessments.input_revisions([ticker])[ticker] != first
    engine.dispose()


@pytest.mark.skipif(not os.environ.get("TEST_POSTGRES_URL"), reason="Disposable Postgres not configured")
def test_price_and_rs_revisions_and_atomic_snapshot_publication(monkeypatch):
    url = os.environ["TEST_POSTGRES_URL"]
    assert make_url(url).database == "audit_tests", "Never run integration writes on a user database"
    engine = create_engine(url)
    sessions = sessionmaker(bind=engine)
    ticker = "TEST_" + uuid4().hex[:12].upper()
    monkeypatch.setattr(prices, "SessionLocal", sessions)
    monkeypatch.setattr(stock_assessments, "SessionLocal", sessions)
    bar = prices.PriceBarWrite(date(2026, 9, 11), 100, 102, 99, 101, 101, 1000)
    prices.upsert_price_bars(ticker, [bar])
    first = stock_assessments.input_revisions()[ticker]
    prices.upsert_price_bars(ticker, [bar])
    assert stock_assessments.input_revisions()[ticker] == first
    assert prices.get_price_cache_metadata(ticker).cache_updated_at is not None
    with sessions() as db:
        instrument = db.scalar(select(Instrument).where(Instrument.ticker == ticker))
        instrument_id = instrument.id
        db.add(RsRating(instrument_id=instrument_id, date=bar.date, source="computed", rating=90,
                        metadata_json={"price_basis_version": RS_PRICE_BASIS_VERSION}))
        db.commit()
    second = stock_assessments.input_revisions()[ticker]
    assert second != first
    with sessions() as db:
        rating = db.scalar(select(RsRating).where(RsRating.instrument_id == instrument_id))
        rating.rating = 95
        db.commit()
    assert stock_assessments.input_revisions()[ticker] != second
    row = stock_assessments.StockAssessmentSnapshotWrite(
        ticker, "Audit", bar.date, 80, 75.0,
        {"ticker": ticker, "warnings_count": 0, "_screening": {"universe_count": 1}},
    )
    stock_assessments.replace_snapshots([row])
    original = stock_assessments.list_all_snapshots()[0]
    stock_assessments.replace_snapshots([row])
    assert stock_assessments.list_all_snapshots()[0].generated_at == original.generated_at
    assert "_screening" not in original.item_json
    result = stock_assessments.query_screening(StockScreeningFilters(complete_only=False), expected_date=bar.date)
    assert result["total_count"] == 1
    assert result["rows"][0]["ticker"] == ticker
    assert result["summary"]["universe_count"] == 1
    assert stock_assessments.query_screening(StockScreeningFilters(complete_only=True), expected_date=bar.date)["total_count"] == 0
    engine.dispose()


@pytest.mark.skipif(not os.environ.get("TEST_POSTGRES_URL"), reason="Disposable Postgres not configured")
def test_redemption_evidence_roundtrip_preserves_existing_instrument_metadata(monkeypatch):
    url = os.environ["TEST_POSTGRES_URL"]
    assert make_url(url).database == "audit_tests"
    engine = create_engine(url)
    monkeypatch.setattr(prices, "SessionLocal", sessionmaker(bind=engine))
    ticker = "TEST_" + uuid4().hex[:12].upper()
    prices.upsert_price_bars(ticker, [prices.PriceBarWrite(date(2026, 2, 6), None, None, None, 3.85, None, None)], source="vontobel:EUR:bid")
    before = prices.list_instrument_metadata([ticker])[ticker]
    evidence = {"amount": 3.91, "currency": "EUR", "valuation_date": "2026-02-06", "payment_date": "2026-02-13", "source_url": "https://markets.vontobel.com/"}
    prices.save_instrument_metadata(ticker, {"fixed_redemption": evidence})
    after = prices.list_instrument_metadata([ticker])[ticker]
    assert after["fixed_redemption"] == evidence
    assert all(after[key] == value for key, value in before.items())
    engine.dispose()


@pytest.mark.skipif(not os.environ.get("TEST_POSTGRES_URL"), reason="Disposable Postgres not configured")
def test_company_split_survives_later_incremental_bars_without_actions(monkeypatch):
    url = os.environ["TEST_POSTGRES_URL"]
    assert make_url(url).database == "audit_tests"
    engine = create_engine(url)
    monkeypatch.setattr(prices, "SessionLocal", sessionmaker(bind=engine))
    ticker = "TEST_" + uuid4().hex[:12].upper()
    split_bar = prices.PriceBarWrite(date(2026, 6, 12), None, None, None, 110, None, None, stock_split=10, split_adjustment_factor=1)
    prices.upsert_price_bars(ticker, [split_bar])
    prices.upsert_price_bars(ticker, [prices.PriceBarWrite(date(2026, 10, 16), None, None, None, 120, None, None)])
    metadata = prices.list_instrument_metadata([ticker])[ticker]
    assert metadata["stock_splits"] == {"2026-06-12": 10.0}
    assert metadata["stock_splits_source"] == "yfinance:corporate_actions"
    assert prices.list_price_bars(ticker)[0].split_adjustment_factor == 1
    engine.dispose()


@pytest.mark.skipif(not os.environ.get("TEST_POSTGRES_URL"), reason="Disposable Postgres not configured")
def test_csv_ranking_uses_validated_fallback_before_limiting(monkeypatch):
    from app.repositories import relative_strength as rs

    engine = create_engine(os.environ["TEST_POSTGRES_URL"])
    monkeypatch.setattr(rs, "SessionLocal", sessionmaker(bind=engine))
    day = date(2026, 11, 16)
    old = date(2026, 11, 13)

    def row(ticker, rating, source="computed", stamp=day, valid=True):
        meta = {"price_basis_version": RS_PRICE_BASIS_VERSION,
                "data_as_of": stamp.isoformat(), "fred_price_as_of": stamp.isoformat()} if valid else {}
        return rs.RsRatingWrite(ticker, stamp, rating, float(rating), float(rating), "test", source, 5, meta)

    rs.upsert_rs_ratings([row("A", 99), row("B", 85), row("C", 98, valid=False), row("D", 97, stamp=old)])
    total, rows = rs.ranked_rs_ratings(source="csv_latest", limit=10, session_date=day)
    assert total == 2 and [r.ticker for r in rows] == ["A", "B"]
    rs.upsert_rs_ratings([row("A", 50, "csv_latest"), row("B", 92, "csv_latest", old)])
    total, rows = rs.ranked_rs_ratings(source="csv_latest", limit=1, session_date=day)
    assert total == 2 and [(r.ticker, r.rating, r.source) for r in rows] == [("B", 85, "computed")]
    _, rows = rs.ranked_rs_ratings(source="csv_latest", limit=10, session_date=day)
    assert [(r.ticker, r.rating) for r in rows] == [("B", 85), ("A", 50)]
    engine.dispose()
