from datetime import date
from types import SimpleNamespace
import pytest
from app.domain.stocks.statement_quality import align, annual_rows, ratios
from app.services.portfolio import calculate_position_size, PortfolioPositionSizeRequest
from app.services.relative_strength import validated_local_rating, RS_PRICE_BASIS_VERSION
from app.data_sources.alpha_client import response_issue
from app.services import daily_opportunities as daily


def four(year, amount):
    return {f"{year}-{end}": amount for end in ("03-31","06-30","09-30","12-31")}


def test_period_integrity_and_average_capital():
    raw=dict(NetIncome=four(2025,5), TotalRevenue=four(2016,20),
             StockholdersEquity={"2019-12-31":200,"2018-12-31":100})
    assert ratios(raw)[:2]==(None,None)
    raw.update(TotalRevenue=four(2025,20), StockholdersEquity={"2025-12-31":200})
    assert ratios(raw)[:2]==(None,25)
    raw["StockholdersEquity"]["2024-12-31"]=100
    assert ratios(raw)[:2]==(13.3,25)
    raw['TotalRevenue']['2025-06-29']=raw['TotalRevenue'].pop('2025-06-30')
    assert ratios(raw)[1] is None


def test_no_loss_bonus_or_equity_sign_flip():
    raw=dict(AnnualNetIncome={f"{y}-12-31":-25 for y in range(2022,2026)},
             AnnualStockholdersEquity={f"{y}-12-31":-100 for y in range(2021,2026)})
    assert len(annual_rows(raw))==4
    assert all(r["roe_pct"] is None for r in annual_rows(raw))
    raw["AnnualStockholdersEquity"]["2025-12-31"]=200
    assert annual_rows(raw)[0]["flag"]=="nonpositive_equity"


def test_explicit_missing_growth_clears_previous_summary():
    row=align(dict(quarterly_eps_growth_pct=32,metadata_json=dict(eps_quarter_history=[
        dict(growth_pct=None,flag="turnaround"),dict(growth_pct=32)])))
    assert row["quarterly_eps_growth_pct"] is None
    assert row["quarterly_eps_accelerating"] is None
    assert align(row.copy())==row


def test_use_stock_date_not_index():
    day=date(2026,12,28)
    row=SimpleNamespace(source="computed",rating=94,date=day,metadata_json=dict(price_basis_version=RS_PRICE_BASIS_VERSION,
            data_as_of=str(day),fred_price_as_of="2026-12-24"))
    assert validated_local_rating(row,min_date=day) is None
    row.metadata_json["fred_price_as_of"]=str(day)
    assert validated_local_rating(row,min_date=day) is row
    assert validated_local_rating(row,min_date=date(2026,12,24)) is None
    row.source = "csv_latest"
    assert validated_local_rating(row,min_date=day) is None


def test_buying_power_and_both_limits():
    def size(**kw):
        return calculate_position_size(PortfolioPositionSizeRequest(depot_value=10000,buy_price=100,**kw))
    assert size(stop_pct=10,beta=1,atr_pct=2,market_atr_pct=2).recommended_max_shares==10
    assert size(stop_pct=.1).recommended_max_shares==100
    assert size(stop_pct=.1,available_cash=399.99).recommended_max_shares==3
    assert size(stop_pct=.1,available_cash=0).recommended_max_shares==0
    assert size(stop_pct=.1,available_cash=100000).recommended_max_shares==100


def test_alpha_notice_is_not_necessarily_rate_limit():
    assert response_issue(200,{"Information":"premium endpoint"})=="access"
    assert response_issue(200,{"Information":"unknown symbol"})=="invalid"
    assert response_issue(429,{})=="limit"
    assert response_issue(200,{"Note":"API rate limit"})=="limit"


def test_shortlist_retries_once_only_and_reloads(monkeypatch):
    calls=[]
    def transient(writes=None,job_id=""):
        calls.append(job_id)
        if len(calls)==1:
            raise daily.AssessmentChanged()
        return 12
    monkeypatch.setattr(daily,"_publish_daily",transient)
    assert daily.refresh_top_daily(job_id="j")==12 and calls==["j","j"]
    calls.clear()
    with pytest.raises(daily.AssessmentChanged):
        daily.refresh_top_daily([1])
    assert len(calls)==1
