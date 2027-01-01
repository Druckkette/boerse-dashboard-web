"""Read-only comparison with historical SIP bars. Never feed unadjusted bars to a split-adjusted series."""
from datetime import datetime, UTC
from zoneinfo import ZoneInfo
from collections import defaultdict
import json
import re
import math
import requests
from sqlalchemy import text
from redis import Redis
from app.db.session import SessionLocal
from app.data_sources.provider_usage import record_provider_event
from app.core_config import get_settings

ZONE = ZoneInfo('America/New_York')
CACHE = "quality:alpaca:last"
ENDPOINT = "https://data.alpaca.markets/v2/stocks/bars"

def safe_bar(b):
    try:
        o,h,low,c,v = [float(b[k]) for k in ('o','h','l','c','v')]
        if not (all(math.isfinite(x) for x in (o,h,low,c,v)) and v>0 and 0<low<=min(o,c)<=max(o,c)<=h):
            return None
        dt = datetime.fromisoformat(b['t'].replace("Z","+00:00"))
        if dt.tzinfo is None:
            return None
        return dict(date=dt.astimezone(ZONE).date().isoformat(),open=o,high=h,low=low,close=c,volume=v)
    except (KeyError,AttributeError,ValueError,TypeError,OverflowError):
        return None

def compare(symbol, rows, key, secret):
    if not re.fullmatch(r'[A-Z][A-Z0-9.]{0,9}',symbol):
        return [],'symbol'
    days={r.date.isoformat():r for r in rows}
    record_provider_event("alpaca_requests")
    try:
        with requests.get(ENDPOINT,headers={"APCA-API-KEY-ID":key,"APCA-API-SECRET-KEY":secret},
             params=dict(symbols=symbol,timeframe='1Day',start=min(days),end=max(days)+'T23:59:59Z',
                         feed='sip',adjustment='raw',asof='-',limit=1000),
             allow_redirects=False,timeout=10) as response:
            if response.status_code!=200:
                return [],'http_'+str(response.status_code)
            data=response.json()
        bars=(data.get("bars") or {}).get(symbol) or []
        seen=set()
        found=[]
        for item in bars:
            bar=safe_bar(item)
            if not bar or bar['date'] not in days:
                continue
            if bar['date'] in seen:
                return [],'ambiguous'
            seen.add(bar['date'])
            old=days[bar['date']]
            match=bool(old.close and math.isclose(bar['close'],old.close,abs_tol=.00001,rel_tol=.000001))
            found.append({**bar,'ticker':symbol,'previous':old.close,'close_matches':match})
        if found:
            record_provider_event("alpaca_valid_count")
        return found,'ok' if found else 'no_history'
    except (requests.RequestException,TypeError,ValueError,AttributeError):
        return [],'unavailable'

def review():
    from app.services.settings import get_runtime_config_value
    key,secret=[get_runtime_config_value(k) for k in ('APCA_API_KEY_ID','APCA_API_SECRET_KEY')]
    if not key or not secret:
        return {'status':'not_configured'}
    with SessionLocal() as db:
        rows=db.execute(text("""
            SELECT i.ticker,p.date,p.close FROM price_bars p JOIN instruments i ON i.id=p.instrument_id
            WHERE p.source='yfinance' AND p.date BETWEEN CURRENT_DATE-400 AND CURRENT_DATE-1
              AND i.currency='USD' AND coalesce(nullif(i.yahoo_symbol,''),i.ticker)=i.ticker
              AND (p.low>least(p.open,p.close) OR p.high<greatest(p.open,p.close) OR p.low<=0 OR p.open<=0)
            ORDER BY p.date DESC,i.ticker LIMIT 250
        """)).all()
    groups=defaultdict(list)
    for r in rows:
        groups[r.ticker].append(r)
    result={'checked':datetime.now(UTC).isoformat(),'statuses':{},'bars':[]}
    for ticker,rs in list(groups.items())[:50]:
        bars,status=compare(ticker,rs,key,secret)
        result['statuses'][ticker]=status
        result['bars'].extend(bars)
        if status in ('http_401','http_403','http_429','unavailable'):
            break
    with Redis.from_url(get_settings().redis_url,socket_timeout=1,socket_connect_timeout=1) as store:
        store.set(CACHE,json.dumps(result,allow_nan=False),ex=8*86400)
    return dict(symbols=len(result['statuses']),observations=len(result['bars']),status='checked')
