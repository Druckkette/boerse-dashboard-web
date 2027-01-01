from datetime import timedelta, date
from types import SimpleNamespace
import pytest
from app.services.provider_queue import fields
from app.data_sources.alpaca_review import safe_bar,compare
from app.services.quality_view import identity,explanation
from app.services import report_refresh as report
from app.workers.tasks.refresh_report_data import source_retry_delay

def test_filter_actual_gaps():
    assert fields({})==["TotalRevenue","AnnualTotalRevenue","NetIncome"]
    a={f'{y}-12-31':10 for y in range(2022,2026)}
    b={f'{y}-{m}':12 for y in range(2024,2026) for m in ['03-31','06-30','09-30','12-31']}
    s={'AnnualTotalRevenue':a,'TotalRevenue':b,'NetIncome':b}
    assert fields(s)==[]
    del b['2024-12-31']
    assert fields(s)==['TotalRevenue']

def test_contiguous_recent_window(monkeypatch):
    end=date.today()
    bars=[SimpleNamespace(date=end-timedelta(days=i),adj_close=100+(i%3)) for i in [180,*range(110)]]
    monkeypatch.setattr(report.prices,'list_price_bars_for_tickers',lambda *a,**k:{'ABC':bars,'SPY':bars})
    assert report.cached_price_beta('ABC')==1
    del bars[3:27]
    assert report.cached_price_beta('ABC') is None

def test_source_priority():
    assert source_retry_delay({'priority':1},{'reason_code':'short_price_history'})==timedelta(hours=2)
    assert source_retry_delay({'priority':50},{'reason_code':'short_price_history'}).days==7
    assert identity("X","001",{"0000000001":["Y"]},{})
    assert not identity("X","001",{"0000000001":["X","Y"]},{})
    assert "Firmenkennung" in identity("X","001",{},{"X":"2"})
    assert '90' in explanation('beta',{'ok':1},80,date.today(),'',date.today())[0]

@pytest.mark.parametrize('bad',[{'h':9},{'o':float('nan')},{'v':0},{'t':'2026-01-03'}])
def test_sip_bounds(bad):
    bar=dict(t="2026-01-03T02:00:00Z",o=10,h=12,l=9,c=11,v=1)
    assert safe_bar(bar)['date']=='2026-01-02'
    assert safe_bar({**bar,**bad}) is None

def test_sip_symbol_and_status(monkeypatch):
    from app.data_sources import alpaca_review as mod
    class Resp:
        status_code=200
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def json(self):return {'bars':{'ABC':[dict(t='2026-01-02T05:00:00Z',o=10,h=12,l=9,c=11,v=2)]}}
    monkeypatch.setattr(mod,'record_provider_event',lambda *a:None)
    monkeypatch.setattr(mod.requests,'get',lambda *a,**k:Resp())
    a=[SimpleNamespace(date=date(2026,1,2),close=11)]
    assert compare('ABC',a,'k','s')[0][0]['close_matches']
    assert compare('XYZ',a,'k','s')==([],'no_history')
    Resp.status_code=403
    assert compare('ABC',a,'k','s')==([],'http_403')

def test_confirmation_is_bound_to_accession_and_values():
    d="2026-09-30"
    old={"primary_cik":"012","enrichment":{"filing_confirmation":{"day":d,"cik":"012","accession":"001","currency":"USD","eps":1,"revenue":5}}}
    meta={"statement_currency":"USD","report_ends":{"DilutedEPS":d,"TotalRevenue":d},"raw_series":{"DilutedEPS":{d:1},"TotalRevenue":{d:5}}}
    assert report.prior_filing_confirmation(old,meta,{"filing":"edgar/001.txt"})
    assert not report.prior_filing_confirmation(old,meta,{"filing":"edgar/002.txt"})
    meta["raw_series"]["DilutedEPS"][d]=2
    assert not report.prior_filing_confirmation(old,meta,{"filing":"edgar/001.txt"})

def test_no_after_close_comparisons_is_not_a_zero_rank_signal():
    from app.services.daily_opportunities import closing_inputs_missing
    d=date(2026,12,29)
    s=SimpleNamespace(date=d,phase='closed')
    assert closing_inputs_missing(s,d,ranked=False,has_comparison=False)
    assert not closing_inputs_missing(s,d,ranked=False,has_comparison=True)
    assert not closing_inputs_missing(s,d,ranked=True,has_comparison=False)
    s.phase='intraday'
    assert not closing_inputs_missing(s,d,ranked=False,has_comparison=False)

def test_earnings_partial_timeout_stops_and_tracks_days():
    from app.data_sources.earnings_client import fetch_nasdaq_earnings_calendar
    import requests
    progress=[]
    failed=[]
    unqueried=[]
    class Mock:
        headers={}
        def get(self,*a,**kw):
            if kw['params']['date']=='2026-12-07':
                return SimpleNamespace(status_code=200,json=lambda:dict(data=dict(rows=[{'symbol':'ABC'}])))
            raise requests.Timeout()
    items=fetch_nasdaq_earnings_calendar(start_date=date(2026,12,7), end_date=date(2026,12,15), session=Mock(),
        progress=lambda *args:progress.append(args),failures_out=failed,unqueried_out=unqueried)
    assert unqueried == ["2026-12-11","2026-12-14","2026-12-15"]
    assert len(items)==1 and len(progress)==4 and failed==['2026-12-08','2026-12-09','2026-12-10']
