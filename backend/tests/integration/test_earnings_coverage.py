from datetime import date, timedelta
import os

import pytest


@pytest.mark.skipif(not os.environ.get("TEST_POSTGRES_URL"), reason="Disposable Postgres not configured")
def test_earnings_coverage_keeps_failed_dates_and_other_yahoo_symbols(monkeypatch):
    from app.repositories import earnings
    from app.db.models import Base,EarningsEvent
    from sqlalchemy import create_engine,select
    from sqlalchemy.orm import sessionmaker
    engine=create_engine(os.environ['TEST_POSTGRES_URL'])
    assert engine.url.database=='audit_tests'
    session=sessionmaker(bind=engine)
    monkeypatch.setattr(earnings,'SessionLocal',session)
    Base.metadata.create_all(engine)
    begin=date.today()+timedelta(days=1800)
    end=begin+timedelta(days=2)
    for source in ['nasdaq','yfinance']:
        def put(rows,partial):
            earnings.replace_earnings_window([earnings.EarningsEventWrite(ticker=t,event_date=d,source=source) for t,d in rows],
                 start_date=begin,end_date=end,replace_sources=(source,),observed_only=partial)
        put([('A',begin),('B',end)],False)
        put([('A',begin)],True)
        with session() as db:
            assert set(db.scalars(select(EarningsEvent.ticker).where(EarningsEvent.source==source,EarningsEvent.event_date.between(begin,end))))=={'A','B'}
        put([],False)
