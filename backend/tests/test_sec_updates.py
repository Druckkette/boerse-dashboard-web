from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
import pytest
import requests

from app.data_sources import edgar_index as index, sec_request as sec, provider_guard as fmp, alpha_client as av
from app.services import filing_events as events
from app.workers.tasks import smart_refresh_market_data as market
from app.services.settings import _runtime_config_response


def test_edgar_dates():
    now=datetime(2026,12,28,21,tzinfo=UTC)
    assert index.index_published(date(2026,12,23), now)
    for day in range(24,29):
        assert not index.index_published(date(2026,12,day), now)
    assert not index.index_published(date(2026,12,28), datetime(2026,12,29,6,tzinfo=UTC))


def test_html_rejected():
    with pytest.raises(ValueError):
        events.parse_daily_index("<html>error</html>",{})


def test_local_duplicate_then_amendment(monkeypatch):
    stamp=datetime.now(UTC).isoformat()
    state={"scanned":{"2026-12-22":"hash"}}
    data={"versions":[stamp,stamp],"latest":"2026-12-23","mapping":{"T":"123"},"ambiguous":[],
          "reports":{"123":[["2026-12-23","10-Q","a","2026-09-30"]]}}
    monkeypatch.setattr(events,"_read_json_setting",lambda k:state)
    monkeypatch.setattr(events,"_write_json_setting",lambda k,v,**kw:state.update(v))
    monkeypatch.setattr(events,"build_index",lambda since:data)
    monkeypatch.setattr(events.universes,"list_universe_tickers",lambda **kw:["T"])
    monkeypatch.setattr(events.fundamentals,"get_latest_fundamentals_for_tickers",lambda t:{})
    work=[]
    monkeypatch.setattr(events,"enqueue",lambda rows: work.extend(rows) or len(rows))
    def run():
        return events.discover_filing_events(today=date(2026,12,28))
    assert run()["events"]==1 and run()["events"]==0
    data["reports"]["123"].append(["2026-12-23","10-Q/A","b","2026-09-30"])
    assert run()["events"]==1 and run()["events"]==0
    assert work[1].payload["expected_period"]=="2026-09-30"
    assert work[1].payload["form"]=="10-Q/A"


def test_local_lookup(tmp_path,monkeypatch):
    monkeypatch.setattr(index.submissions,"cache_dir",lambda:tmp_path)
    for cik in ("0000000001","0000000002"):
        index.save(tmp_path/"issuers.json",{"mapping":{"A":cik}})
        assert index.ticker_map(lambda:pytest.fail("network"),"A")["A"]==cik


def response(status, content=b"",headers=None):
    r=requests.Response()
    r.status_code=status
    r._content=content
    r._content_consumed=True
    r.headers.update(headers or {})
    return r


class Local:
    def __init__(self):self.keys={}
    def ttl(self,k):return self.keys.get(k,-2)
    def set(self,k,v,ex):self.keys[k]=ex
    def eval(self,*a):return 1
    def close(self):pass


@pytest.mark.parametrize("status,body,shared",[(403,b"Denied",False),(403,b"Request Rate Threshold Exceeded",True),(429,b"",True)])
def test_backoff(monkeypatch,status,body,shared):
    store=Local()
    monkeypatch.setattr(sec.Redis,"from_url",lambda *a,**kw:store)
    monkeypatch.setattr(sec,"record_provider_event",lambda *a:None)
    def fetch(url):
        return sec.sec_get(url,user_agent="app test@example.org",requester=lambda *a,**kw:response(status,body))
    with pytest.raises(sec.SecRequestError) as error:
        fetch("https://www.sec.gov/master.idx?secret=hidden")
    assert "hidden" not in str(error.value)
    assert error.value.retry_after == (900 if shared else 7200)
    assert ("provider-backoff:sec" in store.keys)==shared
    assert error.value.reason_code == ("rate_limited" if shared else "access_denied")


def test_fmp_deny_only_one_symbol_and_query(monkeypatch):
    store=Local()
    monkeypatch.setattr(fmp.Redis,"from_url",lambda *a,**kw:store)
    monkeypatch.setattr(fmp,"record_provider_event",lambda *a:None)
    calls=[]
    monkeypatch.setattr(fmp.requests,"get",lambda *a,**kw:calls.append(kw) or response(402))
    for ticker,period in [("A","annual"),("A","annual"),("A","quarter"),("B","annual")]:
        assert fmp.guarded_fmp_get("https://fmp/test",params=dict(symbol=ticker,period=period,apikey="secret"),timeout=1).status_code==402
    assert len(calls)==3 and "secret" not in str(store.keys)


def test_alpha():
    row=dict(fiscalDateEnding="2026-06-30",reportedCurrency="USD",totalRevenue="100",netIncome="-8")
    data=dict(symbol="A",quarterlyReports=[row])
    assert av.parse_income("A",data)["NetIncome"].iloc[0]==-8
    assert av.parse_income("A",{**data,"annualReports":[dict(row,reportedCurrency="EUR")]}) is None
    assert av.parse_income("B",data) is None
    assert av.parse_income("A",dict(data,quarterlyReports=[dict(row,totalRevenue="nan")])) is None
    key="0123456789ABCDEF"
    assert key not in str(_runtime_config_response({"ALPHA_VANTAGE_API_KEY":key}))


def test_only_missing(monkeypatch):
    now=datetime.now(UTC)
    session=SimpleNamespace(date=now.date(),open_at=now-timedelta(hours=1),close_at=now+timedelta(hours=1),phase="intraday")
    syms=[SimpleNamespace(source_ticker=t,yahoo_symbol=t+"-Y") for t in ["A","B"]]
    monkeypatch.setattr(market,"current_price_tickers",lambda *a,**kw:{"A"})
    monkeypatch.setattr(market.job_repository,"update_progress",lambda *a,**kw:None)
    monkeypatch.setattr(market,"raise_if_cancelled",lambda *a:None)
    monkeypatch.setattr(market,"write_price_bars",lambda t,*a,**kw:(int(t=="B"),0))
    def batch(symbols,**kwargs):
        assert symbols==["B-Y"] and kwargs["bounded"]
        return {"B-Y":SimpleNamespace(date=session.date,open=5,high=7,low=5,close=6,adj_close=None,volume=100,
                                       stock_split=0,split_adjustment_factor=1)}
    monkeypatch.setattr(market,"fetch_regular_session_bars_batch",batch)
    assert market._retry_quotes("job",syms,session,progress=80)=={"attempted":1,"written":1}
