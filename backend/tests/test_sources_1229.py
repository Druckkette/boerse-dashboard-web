from datetime import date
from types import SimpleNamespace
import pandas as pd
from app.data_sources import alpha_client as av
from app.data_sources.fundamentals_client import _complement_calendar_revenue
from app.services.report_refresh import comparable_periods

def test_missing_quarter_only_same_calendar_revenue():
    q = pd.Series([20.,30.,40.,18.,24.,32.],index=pd.date_range("2025-06-30",periods=6,freq="QE-DEC"))
    y = pd.Series([90.,100.],index=pd.to_datetime(["2024-12-31","2025-12-31"]))
    raw = {"TotalRevenue":q,"AnnualTotalRevenue":y}
    sources = {key:"yfinance" for key in raw}
    expanded, derived = _complement_calendar_revenue(raw, sources,"USD")
    assert derived["value"] == 10 and expanded["TotalRevenue"].loc["2025-03-31"] == 10
    assert len(raw["TotalRevenue"]) == 6 and len(expanded["TotalRevenue"]) == 7
    assert _complement_calendar_revenue(raw, sources,"unknown")[1] is None
    assert _complement_calendar_revenue(raw, {**sources,"AnnualTotalRevenue":"fmp"},"USD")[1] is None
    assert _complement_calendar_revenue({**raw,"TotalRevenue":q.iloc[1:]},sources,"USD")[1] is None
    assert _complement_calendar_revenue(expanded,sources,"USD")[1] is None
    assert _complement_calendar_revenue({**raw,"AnnualTotalRevenue":y*0.8},sources,"USD")[1] is None

def test_require_matching_dates():
    now=date.today().isoformat()
    ends={k:now for k in ("AnnualDilutedEPS","AnnualTotalRevenue","DilutedEPS","TotalRevenue")}
    assert comparable_periods({"report_ends":ends},"operating_company")
    for bad in ["1900-01-01","2099-12-31",None]:
        assert not comparable_periods({"report_ends":{**ends,"TotalRevenue":bad}},"operating_company")

def test_alpha_cache_and_limits(monkeypatch):
    state={}
    class Cache:
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def get(self,k):return state.get(k)
        def set(self,k,v,ex,nx=False):
            if nx and k in state:
                return False
            state[k]=v.encode()
            return True
        def ttl(self,k):return 100 if k in state else -2
    class Resp(Cache):
        status_code=200
        def json(self):
            return {"symbol":"A","quarterlyReports":[{"fiscalDateEnding":"2025-03-31","reportedCurrency":"USD","netIncome":"12","totalRevenue":"112","comment":"secret"}]}
    calls=[]
    monkeypatch.setattr(av,"Redis",SimpleNamespace(from_url=lambda *args,**kw: Cache()))
    monkeypatch.setattr(av,"reserve_call",lambda *a: calls.append(1) or True)
    monkeypatch.setattr(av,"record_provider_event",lambda *a:None)
    monkeypatch.setattr(av.requests,"get",lambda *a,**kw:Resp())
    def get(t="A"):return av.fetch_income(t,"secret",timeout=1)[0]
    assert get()["NetIncome"].iloc[0]==get()["NetIncome"].iloc[0]==12
    state.pop(next(k for k in state if k.endswith(":A")))
    assert get() is None and len(calls)==1
    assert "secret" not in repr(state)
    state.clear()
    monkeypatch.setattr(Resp,"json",lambda self:{"Information":"unknown symbol"})
    assert not get() and not get() and len(calls)==2
    assert "provider-backoff:alpha" not in state
    assert av.response_issue(200, {"symbol":"A"}) is None
    assert av.response_issue(503,{})=="temporary"
    assert av.response_issue(200,{"Information":"unrecognized note"})=="notice"
    assert av.response_issue(200,{"Information":"your daily limit"})=="limit"

def test_one_history_with_end(monkeypatch):
    import yfinance
    from app.data_sources.yfinance_client import fetch_daily_price_bars_batch
    seen = []
    def download(symbol, **kwargs):
        seen.append((symbol, kwargs))
        return pd.DataFrame()
    monkeypatch.setattr(yfinance, 'download', download)
    assert fetch_daily_price_bars_batch([' ab ', 'AB'], start=date(2026,1,1), end=date(2026,1,5)) == {'AB': []}
    assert len(seen)==1 and seen[0][0]=='AB'
    assert seen[0][1]['start']=='2026-01-01' and seen[0][1]['end']=='2026-01-05'
