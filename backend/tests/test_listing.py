import pandas as pd
from types import SimpleNamespace
from app.services import portfolio as service
from app.domain.portfolio.trade_republic import ISIN_TO_YAHOO


def test_checked_ticker_defaults():
    assert ISIN_TO_YAHOO["US22788C1053"] == "CRWD"
    assert ISIN_TO_YAHOO["MHY2106R1100"] == "LPG"
    assert ISIN_TO_YAHOO["IE00BWBXM617"] == "ZPDH.DE"


def test_respect_explicit_listing_and_currency(monkeypatch):
    item=SimpleNamespace(isin="IE00BWBXM617",ticker="SXLV.L",asset_class="FUND",currency="EUR",source="trade_republic")
    monkeypatch.setattr(service.portfolio_repository, "list_isin_mapping_rows",lambda:[item])
    assert service._automatic_fund_listing([item])
    item.source="manual"
    assert not service._automatic_fund_listing([item])
    item.source="trade_republic"
    item.currency="USD"
    assert not service._automatic_fund_listing([item])


def test_listing_needs_whole_held_period():
    days = pd.to_datetime(["2026-07-07","2026-07-08","2026-07-09"])
    quotes = pd.Series([42.,43.,44.],index=days)
    assert service._covered_euro_listing(quotes,days)
    assert not service._covered_euro_listing(quotes.drop(days[1]),days)
    assert not service._covered_euro_listing(quotes*0,days)
