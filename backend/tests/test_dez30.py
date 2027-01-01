from datetime import datetime
from types import SimpleNamespace
import pytest
import pandas as pd
from app.services.portfolio import _align_price_series_to_calendar
from app.workers.tasks import archive_portfolio_prices as archive

@pytest.mark.parametrize("source,days,expected",[
 ("2026-12-30",["2026-12-30"],[True]),
 ("2026-12-30",["2026-12-30","2026-12-31","2027-01-01","2027-01-04"],[True,True,True,False]),
 ("2026-01-11",["2026-01-09","2026-01-12"],[False,False]),
 ("2026-12-29",["2026-12-29","2026-12-30","2026-12-31"],[True,False,False])])
def test_non_session_year_boundary(source,days,expected):
    result=_align_price_series_to_calendar(pd.Series([44.],index=pd.to_datetime([source])),pd.to_datetime(days),exchange='XETR')
    assert result.notna().tolist()==expected

def test_archive_ignores_open_day(monkeypatch):
    monkeypatch.setattr(archive,'datetime',SimpleNamespace(now=lambda tz:datetime(2026,12,30,6,15,tzinfo=tz)))
    monkeypatch.setattr(archive,'refresh_portfolio_curve_prices',lambda:dict(ok=True,archive_ok=True))
    points=[SimpleNamespace(date="2026-12-29",valuation_complete=True,sp500_index=101,missing_instruments=[]),SimpleNamespace(date="2026-12-30",valuation_complete=False,sp500_index=None,missing_instruments=["X"])]
    monkeypatch.setattr(archive,'get_portfolio_curve',lambda **k:SimpleNamespace(model="execution_history",complete_points=1,total_points=2,points=points))
    result=archive.archive_portfolio_prices.run()
    assert result["total_points"]==result["complete_points"]==1
    assert result["ok"] and not result["partial"] and not result["historical_missing"]

def test_alpha_merges_fiscal_periods_only_once():
    from app.data_sources.fundamentals_client import alpha_additions
    base={"TotalRevenue":pd.Series([300.],index=pd.to_datetime(["2026-09-27"]))}
    more={"TotalRevenue":pd.Series([301.,210.],index=pd.to_datetime(["2026-09-30","2026-06-30"]))}
    merged,added=alpha_additions(base,more)
    assert added=={"TotalRevenue":["2026-06-30"]}
    assert list(merged["TotalRevenue"])==[300.,210.]
    assert not alpha_additions(merged,more)[1]

def test_alpha_failed_fetch_cannot_be_green(monkeypatch):
    from app.services import provider_queue
    from app.workers.tasks.refresh_report_data import prioritize_alpha
    monkeypatch.setattr(provider_queue,'priority_check',lambda:dict(ticker='ABC',status='unavailable'))
    result=prioritize_alpha.run()
    assert result["partial"] and not result["ok"]

def test_nulls_are_not_coverage():
    from app.services.provider_queue import fields
    assert 'NetIncome' in fields({'NetIncome':{str(k):None for k in range(4)}})

def test_no_yahoo_only_derivation_after_alpha_import():
    from app.data_sources.fundamentals_client import fetch_fundamental_enrichment
    previous=dict(instrument_type="operating_company",enrichment={
        "statement_currency":"USD","data_sources":{"revenue":"yfinance"},
        "alpha_periods_added":{"TotalRevenue":["2025-06-30"]},
        "raw_series":{"TotalRevenue":{str(d.date()):20. for d in pd.date_range('2025-06-30',periods=6,freq="QE-DEC")},
                      "AnnualTotalRevenue":{"2024-12-31":90.,"2025-12-31":100.}}})
    result=fetch_fundamental_enrichment("ABC",previous_metadata=previous,allow_fallbacks=False,statements_only=True)
    assert 'revenue_derivation' not in result.metadata
    assert result.metadata['alpha_periods_added']=={'TotalRevenue':['2025-06-30']}

@pytest.mark.parametrize('symbols',[[],['X','Y']])
def test_late_prices_update_only_affected_subset_then_shortlist(monkeypatch,symbols):
    from app.workers.tasks import refresh_stock_assessments as task
    from app.services import stock_screening,daily_opportunities
    calls=[]
    monkeypatch.setattr(task,'_late_price_symbols',lambda:symbols)
    monkeypatch.setattr(task,'raise_if_cancelled',lambda job_id:None)
    monkeypatch.setattr(task.job_repository,'update_progress',lambda *a,**kw:None)
    monkeypatch.setattr(stock_screening,'screen_universe',lambda **kw:calls.append(kw['only_tickers']) or dict(records_written=len(symbols)))
    monkeypatch.setattr(daily_opportunities,'refresh_top_daily',lambda job_id:calls.append(job_id) or dict(ok=True))
    assert task.refresh_late_assessments("late")["records_written"]==len(symbols)
    assert calls==([symbols,"late"] if symbols else [])

def test_late_prices_skip_intraday(monkeypatch):
    from app.services import market_calendar
    from app.workers.tasks.refresh_stock_assessments import _late_price_symbols
    monkeypatch.setattr(market_calendar,'expected_us_market_session',lambda:SimpleNamespace(phase="intraday"))
    assert _late_price_symbols()==[]
