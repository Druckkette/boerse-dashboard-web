"""Private, read-only view over pending work and the evidence for each decision."""
from datetime import UTC, datetime
from time import monotonic
from threading import Lock
from sqlalchemy import text
from app.db.session import SessionLocal
from app.repositories.fundamentals import _missing_required_history_keys
from app.services.provider_queue import priorities
from app.services.statement_review import TECHNICAL, coverage, recent_listing
from app.services.source_status import source_status
from app.services.settings import get_runtime_config_value
from app.data_sources.provider_usage import usage_today
from app.data_sources.edgar_index import ticker_map

LABELS = {'eps_quarter_history':'Quartals-EPS','annual_eps_history':'Jahres-EPS',
          'revenue_quarter_history':'Quartalsumsatz','annual_revenue_history':'Jahresumsatz'}
_lock = Lock()
_cached = None

def identity(ticker, cik, by_cik, mapping):
    if not cik:
        return ''
    cik=str(cik).zfill(10)
    if mapping.get(ticker) and str(mapping[ticker]).zfill(10)!=cik:
        return 'Abweichende SEC-Firmenkennung. Symbol vor Zuordnung prüfen.'
    names=by_cik.get(cik, [])
    if names and ticker not in names:
        return 'Weitere SEC-Symbole derselben Firma prüfen: ' + ', '.join(sorted(names)[:5])
    return ''

def explanation(group, meta, n, last, reason, today):
    if group=='statements':
        if not meta:
            return 'Erster Geschäftsbericht fehlt', 'Fundamentalanalyse fehlt'
        gaps = _missing_required_history_keys(meta)
        return (', '.join(LABELS.get(k,k) for k in gaps) or 'Berichtszeitraum oder Quellenbeleg prüfen',
                'Fundamentalwerte unvollständig' if gaps else 'Aktualität noch offen')
    if group=='beta' and not meta:
        return 'Zuerst Geschäftsbericht laden', 'Beta offen'
    effect = 'Beta offen' if group=='beta' else 'Bewertung fehlt oder ist veraltet'
    if not n:
        return 'Keine verwertbaren Kurse. Symbol und Börsenstatus prüfen',effect
    if not last or (today-last).days>14:
        return 'Kursreihe veraltet. Börsenwechsel oder Handelsende prüfen',effect
    if group=='beta' and n<91:
        return 'Zu kurze Historie für 90 Renditen',effect
    return ('Überschneidung mit SPY und Kurssprünge prüfen' if group=='beta' else 'Kurslänge und Handelsvolumen prüfen'),effect

def pending():
    global _cached
    with _lock:
        if _cached and monotonic() - _cached[0]<90:
            return _cached[1]
        now=datetime.now(UTC)
        mapping=ticker_map()
        aliases={}
        for ticker,cik in mapping.items():
            aliases.setdefault(str(cik).zfill(10),[]).append(ticker)
        with SessionLocal() as db:
            held, watched=priorities(db)
            rows=db.execute(text("""
              SELECT w.ticker,w.data_group AS grp,w.checked_at,w.due_at,w.status,
                     w.result_json->>'reason_code' AS reason, s.metadata_json AS m,
                     i.metadata_json->>'primary_cik' AS cik, px.n,px.last,
                     w.payload_json AS payload, s.fiscal_period, w.result_json->>'review_pause' AS pause,
                     (SELECT coalesce(bool_and(u.valid_to IS NOT NULL AND u.valid_to < CURRENT_DATE),false)
                      FROM universe_members u WHERE u.ticker=w.ticker) AS expired
              FROM refresh_work_items w
              LEFT JOIN instruments i ON i.ticker=w.ticker
              LEFT JOIN LATERAL (
                SELECT metadata_json,fiscal_period FROM fundamental_snapshots s WHERE s.ticker=w.ticker
                ORDER BY s.as_of DESC,s.updated_at DESC LIMIT 1
              ) s ON true
              LEFT JOIN LATERAL (
                SELECT count(*) n,max(p.date) AS last FROM price_bars p
                WHERE w.data_group IN ('assessment','beta') AND p.instrument_id=i.id
                  AND p.source='yfinance' AND p.date>=CURRENT_DATE-400
                  AND (CASE WHEN w.data_group='beta' THEN p.adj_close ELSE p.close END)>0
              ) px ON true
              WHERE w.status IN ('waiting_source','error') AND w.data_group IN ('statements','assessment','beta')
            """)).mappings().all()
        items=[]
        for r in rows:
            m=r.m or {}
            label,effect=explanation(r.grp,m,r.n,r.last,r.reason,now.date())
            warning=identity(r.ticker,m.get('primary_cik') or r.cik,aliases,mapping)
            info = {}
            if r.grp == 'statements':
                category = coverage(m, r.fiscal_period, r.payload)
                label = {"period": "EPS und Umsatz haben abweichende, fehlende oder veraltete Stichtage",
                         "target": "Erwarteter Bericht noch nicht bestätigt",
                         "proof": "Historien vorhanden, Quellenbestätigung offen"}.get(category, label)
                info = dict(coverage=category, listed=recent_listing(m, now.date()), outside=r.expired,
                            technical=r.status == "error" or r.reason in TECHNICAL,
                            pause=r.pause if r.due_at and r.due_at > now else None)
            items.append(dict(**info,symbol=r.ticker,group=r.grp,reason=r.reason or r.status,detail=label,
                              effect=effect,held=r.ticker in held,watched=r.ticker in watched,
                              checked=r.checked_at,due=r.due_at,warning=warning,
                              last=r.last, observations=r.n if r.grp!='statements' else None))
        items.sort(key=lambda i:(not i['held'],not i['watched'],i['symbol'],i['group']))
        result={'at':now,'items':items}
        _cached=(monotonic(),result)
        return result

def review_status():
    import json
    from redis import Redis, RedisError
    from app.core_config import get_settings
    from app.data_sources.alpaca_review import CACHE
    try:
        with Redis.from_url(get_settings().redis_url, socket_timeout=.5, socket_connect_timeout=.5) as store:
            return json.loads(store.get(CACHE) or "{}")
    except (RedisError, ValueError):
        return {}


def view():
    s=source_status()
    u=usage_today()
    return {**pending(),'comparison':review_status(),'usage':u,'sources':s,'alpaca':all(get_runtime_config_value(k) for k in
            ('APCA_API_KEY_ID','APCA_API_SECRET_KEY'))}
