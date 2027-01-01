#!/usr/bin/env python3
"""Build a single source snapshot for the authenticated dashboard and internal services. Defaults to verification only."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
PROJECT = 'dashboard-mini-production'
HOME = Path.home() / '.local/share' / PROJECT
LIVE = HOME / 'live.override.yml'
API = ('backend', 'worker', 'report-worker', 'interactive-worker', 'portfolio-worker',
       'scheduler', 'monitor', 'member-api', 'member-admin')
WEB = ('frontend', 'frontend-beta')
ALL = API + WEB
INPUTS = ('backend/app', 'backend/docker-entrypoint.sh', 'backend/requirements.lock',
          'frontend/public', 'frontend/src', 'frontend/tests', 'frontend/eslint.config.mjs', 'frontend/package.json', 'frontend/package-lock.json',
          'frontend/docker-entrypoint.sh', 'frontend/tsconfig.json', 'frontend/next.config.ts',
          'frontend/postcss.config.mjs', 'frontend/next-env.d.ts', 'infra/mini/Dockerfile.api',
          'infra/mini/redirect.cjs', 'infra/mini/Dockerfile.web', 'infra/members/install.sql', 'infra/mini/verify_members.py')


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def docker(*args, data=None, show=False):
    result = subprocess.run(['docker', *args], input=data, text=True, check=True,
                            stdout=None if show else subprocess.PIPE)
    return (result.stdout or '').strip()


def snapshot(dest=None):
    digest = hashlib.sha256()
    for name in INPUTS:
        root = ROOT / name
        require(root.exists(), 'Missing input ' + name)
        for file in sorted(root.rglob('*')) if root.is_dir() else [root]:
            rel = file.relative_to(ROOT)
            if set(rel.parts) & {'__pycache__', '.pytest_cache', '.next', 'node_modules'}:
                continue
            require(not file.is_symlink(), 'Symlink in build: ' + str(rel))
            if file.is_dir() or file.suffix in {'.pyc', '.orig', '.bak'} or file.name == '.DS_Store':
                continue
            if str(rel) == 'backend/app/beta_api_policy.json':
                continue  # copied from the shared policy in frontend/src
            require(not file.name.startswith('.env') and file.suffix not in {'.key','.pem','.env'},
                    'Unexpected file ' + str(rel))
            content = file.read_bytes()
            if name == 'backend/requirements.lock':
                require(hashlib.sha256(content).hexdigest() ==
                        'd4af396910e37e756db3f99a133ceadf18650a12926020e381b0fa884942927b',
                        'Update and validate the local API dependency image first')
            digest.update(str(rel).encode() + b'\0' + hashlib.sha256(content).digest())
            if dest:
                out = dest / rel
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(content)
                out.chmod(0o644)
    return digest.hexdigest()[:20]


def tags(version):
    return {s: 'dashboard-shared:' + ('api-' if s in API else 'web-') + version for s in ALL}


def build(dest, version):
    docker('run','--rm','--network','none','-v',str(dest / 'frontend') + ':/src:ro',
           'boerse-ux-deps:a8f420aaddee09e4','sh','-ec',
           'cd /app; test -f /src/tests/beta-security.test.mjs; cp -R /src/. .; npm test; npm run typecheck; npm run lint',show=True)
    for kind in ('api', 'web'):
        image = 'dashboard-shared:' + kind + '-' + version
        docker('build', '--network=none', '--pull=false', '--provenance=false', '--label', 'dashboard.release=' + version,
               '-t', image, '-f', str(dest / ('infra/mini/Dockerfile.' + kind)), str(dest), show=True)


def compose(file, *args, show=False):
    return docker('compose', '--env-file', str(HOME / '.env.nas'), '-p', PROJECT,
                  '-f', str(HOME / 'compose.yml'), '-f', str(HOME / 'mini.override.yml'),
                  '-f', str(file), '--profile', 'beta', *args, show=show)


def override(old, version):
    # Preserve the local networks, secret references and resource limits verbatim.
    body = re.sub(r'^x-dashboard-(?:api|web): .*\n', '', old, flags=re.M)
    body = body.replace('env_file: [members/api.env]', 'env_file: [members/api.env, members/owner.env]')
    body = body.replace('env_file: [members/manager.env]', 'env_file: [members/manager.env, members/owner.env]')
    body = body.replace('env_file: [members/api.env, members/owner.env]',
                        'env_file: [members/api.env, members/owner.env, members/webpush.env]')
    if "members/webpush.env" not in body.split("  monitor:\n")[1].split("  scheduler:\n")[0]:
        body = body.replace("  monitor:\n", "  monitor:\n    env_file: [members/owner.env, members/webpush.env]\n", 1)
    if '    user: member' not in body.split('  member-admin:\n')[1].split('  frontend:\n')[0]:
        body = body.replace('  member-admin:\n', '  member-admin:\n    user: member\n'
                            '    entrypoint: ["python", "-m", "uvicorn"]\n', 1)
    body = body.replace('    ports: ["127.0.0.1:14303:8000"]', '    ports: !reset []')
    body = body.replace('networks: [default, localadmin]', 'networks: [default]')
    body = body[:body.index('  frontend:\n')] + """  frontend:
    image: *dashboard_web
    user: node
    entrypoint: ["node", "/app/redirect.cjs"]
    command: []
    env_file: !reset []
    environment: !override
      APP_PUBLIC_ORIGIN: "https://fumificate.myds.me:3001"
    volumes: !reset []
    networks: !override [ingress]
    depends_on: !reset {}
    read_only: true
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
""" + body[body.index('  frontend-beta:\n'):]
    for service in ALL:
        anchor = 'dashboard_api' if service in API else 'dashboard_web'
        pattern = r'(^  ' + re.escape(service) + r':\n(?:    (?!image:).*\n)*?    image: )[^\n]+'
        body, n = re.subn(pattern, r'\g<1>*' + anchor, body, flags=re.M)
        require(n == 1, 'Expected one image for ' + service)
    if '    user: member' not in body.split('  member-api:\n')[1].split('  member-admin:\n')[0]:
        body = body.replace('  member-api:\n', '  member-api:\n    user: member\n'
                            '    entrypoint: ["python", "-m", "uvicorn"]\n', 1)
    return ('x-dashboard-api: &dashboard_api ' + tags(version)['backend'] + '\n' +
            'x-dashboard-web: &dashboard_web ' + tags(version)['frontend'] + '\n' + body)


def ranking_migration(src):
    """Update existing account views and future provisioning in one transaction."""
    sql = (src / "infra/members/install.sql").read_text()
    push = sql.split("-- BEGIN web push")[1].split("-- END web push")[0]
    provision = sql[sql.index("CREATE FUNCTION bob.provision"):sql.index("CREATE FUNCTION bob.purge")]
    views = provision.split("-- BEGIN account projections")[1].split("-- END account projections")[0]
    target = hashlib.md5(provision.split("$$")[1].encode()).hexdigest()
    return f"""
BEGIN;
SET LOCAL lock_timeout='8s';
SET LOCAL statement_timeout='45s';
LOCK TABLE bob.accounts IN SHARE ROW EXCLUSIVE MODE;
{push}
DO $check$
BEGIN
 IF (SELECT md5(prosrc) FROM pg_proc WHERE oid='bob.provision(text,text)'::regprocedure)
      NOT IN ('af4ba994885f1caa890617640a1af5ce','8a339d8f47f5a87ce2fc9d351febc781','{target}') THEN
   RAISE EXCEPTION 'Unexpected account provisioning version';
 END IF;
END $check$;
{provision.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)}
DO $migrate$
DECLARE ns text;
BEGIN
 FOR ns IN SELECT 'bob_u_' || id FROM bob.accounts LOOP
   {views}
 END LOOP;
END $migrate$;
COMMIT;
"""


def probe(image, src):
    """No published ports, production secrets, network or production volumes."""
    name = 'dashboard-pair-check-' + uuid.uuid4().hex[:12]
    deps = HOME / 'pair-test-deps'
    require((deps / 'httpx').is_dir(), 'Missing local httpx test adapter')
    docker('run', '-d', '--rm', '--name', name, '--network', 'none',
           '-e', 'POSTGRES_HOST_AUTH_METHOD=trust', '-e', 'POSTGRES_DB=twin',
           '--tmpfs', '/var/lib/postgresql/data', 'postgres:16-alpine')
    try:
        for _ in range(60):
            if subprocess.call(['docker','exec',name,'pg_isready','-h','127.0.0.1','-U','postgres'],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
                break
            time.sleep(.5)
        else:
            raise RuntimeError('Test postgres unavailable')
        client = ['run','-i','--rm','--network','container:' + name,'--entrypoint','python',
                  '-e','DATABASE_URL=postgresql+psycopg://postgres@127.0.0.1/twin',
                  '-e','REDIS_URL=redis://127.0.0.1:6379/9']
        docker(*client, image, '-', data="""from app.db.models import Base
from app.db.session import engine
from app.main import app
from app.members import context
assert not context.enabled
Base.metadata.create_all(engine)
from datetime import datetime, UTC, date, timedelta
from app.db.models import Instrument, PriceBar
from app.db.session import SessionLocal
from app.services.settings import get_app_settings
from app.repositories.settings import write_settings
from app.repositories.universes import upsert_universe_members
from app.services.workspace import add_watchlist_ticker
from app.services.stock_screening import screen_universe
from app.services.market_calendar import expected_us_market_session
from sqlalchemy import select
weights = get_app_settings().model_dump()
weights["assessment_score_weights"]["overall"].update(technical=43, fundamental=17)
write_settings(weights)
upsert_universe_members(key="us_common_stocks",name="Sample",source="local",tickers=["SAMPLE"])
add_watchlist_ticker("WATCHONLY")
day = expected_us_market_session().date
with SessionLocal.begin() as s:
    for t in ["WATCHONLY","SAMPLE"]:
        ins = s.scalar(select(Instrument).where(Instrument.ticker==t))
        if not ins:
            ins = Instrument(ticker=t,name=t,yahoo_symbol=t)
            s.add(ins)
            s.flush()
        ins.metadata_json = {"price_revision": "constant-test-revision"}
        for i in range(310):
            v=100+i*.2
            s.add(PriceBar(instrument_id=ins.id,date=day-timedelta(days=309-i),
                open=v-.3,low=v-1,high=v+1,close=v,adj_close=v,volume=1000000,fetched_at=datetime.now(UTC)))
assert screen_universe()["records_written"] == 2
""")
        docker('exec','-i',name,'psql','-Xq','-v','ON_ERROR_STOP=1','-v','api_pass=local',
               '-v','manager_pass=local','-U','postgres','twin',
               data=(src / 'infra/members/install.sql').read_text() + """
CREATE TABLE public.alembic_version(version_num varchar(32));
INSERT INTO bob.accounts(id,email,name) VALUES
(repeat('1',32),'one@example.invalid','one'),(repeat('2',32),'two@example.invalid','two');
SELECT bob.provision(id,repeat('a',64)) FROM bob.accounts;
-- Simulate an existing pre-isolation account. The second account is freshly provisioned.
DO $test$
DECLARE ns text := 'bob_u_' || repeat('1',32);
BEGIN
  EXECUTE format('DROP VIEW %I.market_rs_config',ns);
  EXECUTE format('CREATE OR REPLACE VIEW %1$I.stock_assessment_snapshots AS
    SELECT * FROM %1$I.own_stock_assessment_snapshots UNION ALL SELECT * FROM public.stock_assessment_snapshots',ns);
  EXECUTE format('CREATE OR REPLACE VIEW %1$I.daily_stock_opportunities AS
    SELECT * FROM %1$I.own_daily_stock_opportunities UNION ALL SELECT * FROM public.daily_stock_opportunities',ns);
END $test$;
""")
        docker('exec','-i',name,'psql','-Xq','-v','ON_ERROR_STOP=1','-U','postgres','twin',
               data=ranking_migration(src))
        member_client = [*client,'--user','member','-e','APP_MEMBERS=1','-e','MEMBER_SEED=isolated-local',
               '-e','MEMBER_DSN=postgresql://bob_access@127.0.0.1/twin',
               '-v',str(deps) + ':/pair:ro','-e','PYTHONPATH=/app:/pair',
               image,'-']
        docker(*member_client,data=(src / 'infra/mini/verify_members.py').read_text(),show=True)
        docker('exec','-i',name,'psql','-Xq','-v','ON_ERROR_STOP=1','-U','postgres','twin',
               data="""UPDATE price_bars SET high=171,close=170,adj_close=170,fetched_at=now()
                    WHERE instrument_id=(SELECT id FROM instruments WHERE ticker='SAMPLE')
                    AND date=(SELECT max(date) FROM price_bars);""")
        docker(*member_client, data="""from app.members import context,tasks
from app.services.stocks import get_stock_assessment_ranking
from app.repositories import stock_assessments
from app.services.market_calendar import expected_us_market_session
from app.schemas import StockScreeningFilters
from unittest.mock import patch
context.current.set("2"*32)
assert get_stock_assessment_ranking().rows[0].last_close == 161.8
day = expected_us_market_session().date
assert stock_assessments.query_screening(StockScreeningFilters(),expected_date=day)["summary"]["stale_count"]==1
tasks.check_ranking()
tasks.screen_pool.shutdown(wait=True)
row, = get_stock_assessment_ranking().rows
assert row.ticker=="SAMPLE" and row.last_close==170 and row.calculation["weights"]["overall"]["technical"]==30
assert stock_assessments.query_screening(StockScreeningFilters(),expected_date=day)["summary"]["stale_count"]==0
with patch.object(tasks, "submit") as submit:
    tasks.check_ranking()
    submit.assert_not_called()
print("Same-session correction and personal recalculation OK")
""",show=True)
        # Verify the same preferred and missing CSV symbols in both database roles.
        verify_rs = """from app.services.relative_strength import get_relative_strength_for_ticker, get_relative_strength_ranking
from app.services.stocks import _load_assessment_inputs
def verify_rs_selection():
    expected = {"SAMPLE": ("csv_latest", 71), "WATCHONLY": ("computed", 83)}
    ranking = get_relative_strength_ranking()
    assert ranking.total_count == 2 and {r.ticker: (r.source, r.rating) for r in ranking.rows} == expected
    for ticker, (source, value) in expected.items():
        detail = get_relative_strength_for_ticker(ticker)
        assert detail.found and detail.source == source and detail.item.rating == value
    inputs = _load_assessment_inputs(list(expected), strict=True)
    assert {t: (row.source, row.rating) for t, row, _ in inputs} == expected
"""
        docker(*client, image, '-', data=verify_rs + """from app.schemas import SettingsPatch
from app.services.settings import update_app_settings
from app.services.market_calendar import completed_us_market_session
from app.repositories.relative_strength import RS_PRICE_BASIS_VERSION, RsRatingWrite, upsert_rs_ratings
day = completed_us_market_session().date
meta = {"price_basis_version": RS_PRICE_BASIS_VERSION, "data_as_of": str(day), "fred_price_as_of": str(day)}
upsert_rs_ratings([RsRatingWrite(t, day, n, float(n), float(n), "test", src, 2, meta)
                   for t, n, src in [("SAMPLE", 96, "computed"), ("WATCHONLY", 83, "computed"),
                                     ("SAMPLE", 71, "csv_latest")]])
update_app_settings(SettingsPatch(rs_rating_source="csv_latest"))
verify_rs_selection()
print("Owner RS selection and fallback OK")
""",show=True)
        docker(*member_client, data=verify_rs + """from app.members import context, tasks
from app.services.settings import get_app_settings
from app.services.relative_strength import configured_rs_source
from app.services.freshness import _configured_rs_source
from app.db.session import SessionLocal
from unittest.mock import patch
for ch in ("1", "2"):
    context.current.set(ch*32)
    assert configured_rs_source() == get_app_settings().rs_rating_source == "csv_latest"
    verify_rs_selection()
    with SessionLocal() as db:
        assert _configured_rs_source(db) == "csv_latest"
    with context.connect() as db:
        assert db.execute("SELECT * FROM market_rs_config").fetchall() == [("csv_latest",)]
with patch.object(tasks, "submit") as submit:
    tasks.check_ranking()
    submit.assert_called_once()
print("Central RS source, member fallback, freshness and ranking invalidation OK")
""",show=True)
        verify_day = """from app.db.models import Instrument, Position
from app.db.session import SessionLocal
from app.api.v1.portfolio import snapshot
from app.services.market_calendar import expected_us_market_session, previous_us_market_session_date
from sqlalchemy import select
def verify_day():
    assert not snapshot().positions
    with SessionLocal.begin() as db:
        instrument = db.scalar(select(Instrument).where(Instrument.ticker == "SAMPLE"))
        db.add(Position(instrument_id=instrument.id, ticker="SAMPLE", shares=10, buy_price=120, currency="USD"))
    day = expected_us_market_session().date
    previous = previous_us_market_session_date(day)
    result = snapshot()
    assert result.currency == "USD" and result.total_value == 1700
    assert result.day and result.day.previous_dates == [str(previous)]
    difference = round(10 * (170 - (100 + (309 - (day - previous).days) * .2)), 2)
    assert result.day.amount == difference and result.day.contributions == {"SAMPLE": difference}
    assert result.day.percent == round(100 * difference / (1700 - difference), 2)
"""
        docker(*client, image, '-', data=verify_day + """verify_day()
print("Owner daily portfolio comparison OK")
""", show=True)
        docker(*member_client, data=verify_day + """from app.members import context
context.current.set("2"*32)
verify_day()
context.current.set("1"*32)
assert not snapshot().positions and snapshot().day is None
print("Member daily portfolio comparison and account isolation OK")
""", show=True)
    finally:
        docker('rm','-f',name)


def validate(file, version):
    cfg = json.loads(compose(file, 'config', '--format', 'json'))['services']
    for service, image in tags(version).items():
        obj = cfg[service]
        require(obj['image'] == image, 'Image mismatch for ' + service)
        member = service in ('member-api', 'frontend-beta')
        require((obj.get('environment', {}).get('APP_MEMBERS') == '1') == member,
                'Wrong account mode on ' + service)
    front, redirect = cfg['frontend-beta'], cfg['frontend']
    require(front['environment']['API_INTERNAL_BASE_URL'] == 'http://member-api:8000'
            and not front.get('volumes') and redirect['entrypoint'] == ['node','/app/redirect.cjs']
            and not redirect.get('volumes') and set(redirect['environment']) == {'APP_PUBLIC_ORIGIN'}
            and front['environment']['APP_PUBLIC_ORIGIN'] == redirect['environment']['APP_PUBLIC_ORIGIN'],
            'Unexpected frontend configuration')
    push = cfg["member-api"]["environment"].get("WEBPUSH_PRIVATE_KEY")
    require(push and cfg["monitor"]["environment"].get("WEBPUSH_PRIVATE_KEY") == push
            and cfg["monitor"]["environment"].get("DASHBOARD_OWNER_ID") == cfg["member-api"]["environment"].get("DASHBOARD_OWNER_ID")
            and all("WEBPUSH_PRIVATE_KEY" not in cfg[key].get("environment", {})
                    for key in ALL if key not in ("member-api", "monitor")), "Web Push configuration invalid")
    master = cfg['member-admin']
    uid = master['environment'].get('DASHBOARD_OWNER_ID', '')
    require(re.fullmatch('[a-f0-9]{32}',uid) and cfg['member-api']['environment'].get('DASHBOARD_OWNER_ID') == uid
            and master['user']=='member' and master['read_only'] and not master.get('ports')
            and not cfg['backend'].get('ports'), 'Owner or management isolation missing')
    # Never release a site without a valid, active administrator.
    active = docker('exec','-i',PROJECT+'-postgres-1','psql','-qAtX','-v','ON_ERROR_STOP=1',
                    '-U','boerse','boerse_cutover',data="BEGIN READ ONLY; SELECT count(*) FROM bob.accounts "
                    + "WHERE id='" + uid + "' AND password IS NOT NULL AND NOT disabled; COMMIT;")
    require(active == '1', 'Administrator account unavailable')
    m = cfg['member-api']
    require(m['user'] == 'member' and m['read_only'] and not m.get('ports')
            and m['entrypoint'] == ['python', '-m', 'uvicorn']
            and m['command'][0] == 'app.members.api:app'
            and m['environment']['SCHEDULER_ENABLED'] == 'false'
            and not m.get('volumes') and set(cfg['frontend-beta']['networks']) == {'members'},
            'Member isolation failed')


def idle():
    counts = docker('exec','-i',PROJECT + '-postgres-1','psql','-qAtX','-v','ON_ERROR_STOP=1',
                    '-U','boerse','boerse_cutover',data=r"""
BEGIN READ ONLY;
SELECT (SELECT count(*) FROM jobs WHERE status IN ('running','queued'))
     + (SELECT count(*) FROM refresh_work_items WHERE status='running');
SELECT 'SELECT count(*) FROM '||quote_ident(schemaname)||'.jobs WHERE status IN (''running'',''queued'');'
 FROM pg_tables WHERE schemaname LIKE 'bob_u_%' AND tablename='jobs' \gexec
COMMIT;
""")
    return bool(counts) and all(x == '0' for x in counts.splitlines())


def inspect_pair(version, starting=False):
    validate(LIVE, version)
    for service, image in tags(version).items():
        name = PROJECT + '-' + service + '-1'
        state = docker('inspect','--format','{{.Image}} {{.State.Running}} {{.RestartCount}} '
                       '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}',name).split()
        image_id = docker('image','inspect','--format','{{.Id}}',image)
        require(state[0] == image_id and state[1] == 'true' and state[3] in ('healthy','none'),
                service + ' not ready or running another image')
        if starting and service in API[1:-2]:
            marker = 'beat: Starting' if service == 'scheduler' else ' ready.'
            logs = subprocess.run(['docker', 'logs', '--tail', '250', name], text=True,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True).stdout
            require(marker in logs, 'Waiting for ' + service)
        if service in ('member-api','member-admin'):
            require(docker('inspect','-f','{{.Config.User}}',name) == 'member', 'Wrong API user')
    for address, expected in [('13001/api/v1/jobs/quality','410'), ('13001/','302'),
                              ('13002/api/v1/admin/accounts','401'),('13002/api/v1/admin/jobs/quality','401'), ('13002/','200'),
                              ('13002/api/v1/account/me','401'), ('13002/setup','404')]:
        code = subprocess.check_output(['curl','--noproxy','*','--max-time','15','-s',
                                        '-o','/dev/null','-w','%{http_code}',
                                        'http://127.0.0.1:' + address], text=True)
        require(code == expected, 'Unexpected HTTP status ' + code + ' for ' + address)
    for svc, path in [('member-admin', '/accounts'), ('member-api', '/api/v1/admin/accounts')]:
        code = docker('exec', PROJECT+'-'+svc+'-1','python','-c',
                      "import requests;print(requests.get('http://127.0.0.1:8000"+path+"',timeout=6).status_code)")
        require(code in ('401','403'), 'Missing login enforcement')
    print('Dashboard verified:', version, '9 internal services, one dashboard, legacy redirect, access checks OK', flush=True)


def replace(text):
    with tempfile.NamedTemporaryFile(mode='w', dir=HOME, delete=False) as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, LIVE)


def start():
    # The stateless legacy redirect can ignore SIGTERM as PID 1. Bound its stop
    # before Compose takes down the dashboard. Workers keep their drain timeout.
    compose(LIVE, 'stop', '--timeout', '3', 'frontend', show=True)
    compose(LIVE,'up','-d','--no-deps','--timeout','720','--no-build','--pull','never',*ALL,show=True)


def deploy(old, new, version, src):
    for _ in range(90):
        if idle():
            break
        time.sleep(5)
    else:
        raise RuntimeError('Jobs still active, no change')
    require(snapshot() == version and LIVE.read_text() == old, 'Source or configuration changed')
    backup = HOME / ('live.override.before-pair-' + time.strftime('%Y%m%d-%H%M%S') + '.yml')
    with backup.open('x') as out:
        out.write(old)
    require(idle(), 'New jobs started, no change')
    # Views restrict reads only. Keep the restriction even if an image rolls back.
    docker('exec','-i',PROJECT+'-postgres-1','psql','-Xq','-v','ON_ERROR_STOP=1',
           '-U','boerse','boerse_cutover',data=ranking_migration(src))
    replace(new)
    try:
        start()
        for attempt in range(35):
            try:
                inspect_pair(version, starting=True)
                return
            except (RuntimeError, subprocess.CalledProcessError) as exc:
                if attempt == 34:
                    raise
                print('Starting:',type(exc).__name__,flush=True)
                time.sleep(4)
    except BaseException:
        require(LIVE.read_text() == new, 'Concurrent change, check ' + str(backup))
        print('Restoring previous pair from',backup,flush=True)
        replace(old)
        start()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--apply', action='store_true')
    mode.add_argument('--status', action='store_true')
    args = parser.parse_args()
    os.umask(0o077)
    with (HOME / '.dashboard-release.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.status:
            inspect_pair(snapshot())
            return
        old = LIVE.read_text()
        with tempfile.TemporaryDirectory(dir=HOME) as tmp:
            src = Path(tmp)
            version = snapshot(src)
            new = override(old, version)
            with tempfile.NamedTemporaryFile(mode='w', dir=HOME, suffix='.yml') as f:
                f.write(new)
                f.flush()
                validate(Path(f.name), version)
            if old == new:
                inspect_pair(version)
            else:
                build(src, version)
            probe(tags(version)['backend'], src)
            print('Candidate checked:',version,flush=True)
            if args.apply and new != old:
                deploy(old, new, version, src)


if __name__ == '__main__':
    main()
