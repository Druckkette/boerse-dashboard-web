# NAS Deployment

This deployment target runs the same backend image for API, worker, report worker, scheduler and migrations.

For the optional restricted second frontend, see [Beta deployment on Synology](nas-beta.md).

## GHCR Login

Create a GitHub personal access token with `read:packages`. On the NAS:

```bash
echo "GHCR_TOKEN" | docker login ghcr.io -u GITHUB_USER --password-stdin
```

For public packages, login may not be required. Private packages require the token.

## First Setup

```bash
cd /volume1/docker/boerse-dashboard-web
cd infra
cp .env.nas.example .env.nas
# Set IMAGE_TAG to the full 40-character SHA of a successful docker-publish run.
vi .env.nas
docker compose --env-file .env.nas -f docker-compose.nas.yml pull
docker compose --env-file .env.nas -f docker-compose.nas.yml --profile migrate run --rm migrate
docker compose --env-file .env.nas -f docker-compose.nas.yml up -d
```

Set at least `POSTGRES_PASSWORD`, `DATABASE_URL`, `APP_AUTH_USER` and `APP_AUTH_PASSWORD` for the
first start. Later Security/Auth changes can be made in `/setup`. Keep `APP_AUTH_ENABLED=1` for NAS
use. Browser API traffic goes through the protected Next.js
frontend at `/api/v1`; the internal FastAPI target `http://backend:8000` is set centrally in
`docker-compose.nas.yml` and does not need to be configured in `.env.nas`.
Keep `API_RATE_LIMIT_ENABLED=1` for NAS use. The default example allows 240 backend requests per
60 seconds per client and excludes health/docs endpoints, which is enough for normal dashboard
polling but helps if the backend port is accidentally exposed.
Set `API_ACCESS_LOG_ENABLED=1` to add compact JSON request logs. Each response also carries
`X-Request-ID`, which makes browser/network errors easier to match with container logs.

`BACKEND_BIND=127.0.0.1` keeps FastAPI reachable only from the NAS host itself. Change it to
`0.0.0.0` only for deliberate temporary debugging, for example to open `/docs` from another machine.
If the backend port is exposed publicly, it is outside the frontend Basic Auth gate.

Set `CORS_ORIGINS` to the NAS frontend origin if you intentionally use direct backend calls.
Optional Pushover secrets go into the same private file:

```bash
PUSHOVER_USER_KEY=...
PUSHOVER_APP_TOKEN=...
PUSHOVER_DRY_RUN=0
FMP_API_KEY=...
```

`FMP_API_KEY` is optional. SEC Companyfacts is the primary statement source; yfinance fills
remaining gaps. FMP is used only if required history is still unavailable and a key is configured.

After restart, open `/settings` and run **Pushover-Testjob**. If either secret is missing, the job is
marked `skipped` instead of crashing the app.

Open `http://NAS-IP-ODER-HOSTNAME:3000/jobs` for the first data bootstrap and click
**Alles initialisieren** only when the database is empty or you deliberately want a full rebuild.
For normal operation use **Alles smart aktualisieren**. This smart worker job checks
freshness first and runs only the missing or stale parts: position prices, market prices, breadth,
RS ratings, institutional 13F data and the ATR position monitor path where needed. 13F/SEC is only
started when reports are missing or stale, so it is not downloaded on every daily market refresh.
You do not have to copy CSV files into a container or run `curl` commands manually.

The scheduler runs the same smart refresh automatically at 16:00 and 22:30 Europe/Berlin time on
US trading weekdays.
Scheduled runs force the market-data path, so price cache, breadth snapshots and RS ratings are
rebuilt even if the generic freshness window still marks yesterday's data as fresh.
Each run resolves the complete stored US common-stock universe (up to 10,000 members), fetches only
the missing trading days in yfinance batches, and then computes one complete Breadth and RS
snapshot. A single-stock page refresh never overwrites this universe-wide RS percentile.
The internal RS rating copies Fred's original scorer and qcut percentile rules, using
independently fetched Yahoo auto_adjust=True histories and Fred's Nasdaq/profile filters.
The technical stock/SPY line stays separate. Only completed US sessions are published.
Model version 3 and the exact comparison are documented in
[relative-strength-fred.md](relative-strength-fred.md).
The freshness check follows the NYSE calendar and requires at least 95% current universe coverage
plus the complete set of index, volatility, equal-weight and sector helper symbols. If this quality
gate fails, Breadth and locally computed RS are not rebuilt from a partial price set.

The Earnings Calendar runs at 15:50 and 22:20, immediately before the two main refreshes. Nasdaq
is the primary provider for a rolling 35-day window; Yahoo and optional FMP are fallbacks.
Fundamentals are different from market prices: the NAS
processes at most 250 oldest or missing snapshots per run and rotates the full universe over a
14-day freshness window. Companies with earnings from three days ago through tomorrow are
refreshed first, even if their snapshot would otherwise still be considered fresh. Opening a stock
checks its price once per expected NYSE session in the browser and refreshes stale/missing
fundamentals for that ticker once per Berlin calendar day. 13F data remains quarterly
freshness-gated.

The RS source is selectable in Settings. `computed` is the NAS-local calculation from cached prices
and is the recommended default. `csv_latest` imports the daily `Fred6725/rs-log` GitHub CSV and
derives its effective market date from the published GitHub update. A stale source file cannot
make the dashboard appear current. The provider has its own universe, so it is validated by source
date and a minimum of 4,000 ratings rather than against the local universe membership.
Freshness-only repair runs at 18:45 and 01:15 retry missing stages after the two main windows; they
do not force another complete universe refresh when the quality gates are already green.
The market page itself only reads prepared Postgres snapshots and does not start live yfinance or
breadth recalculations while you open the dashboard.

The bootstrap does not have to be repeated after normal container restarts. Postgres data lives in
the Docker volume; repeat the full setup only after an empty/reset database, after restoring a clean
volume, or when you deliberately want a different universe or longer history.

The `/settings` page also shows **Systemstatus**. It checks Postgres, Alembic migration revision and
Redis without blocking the UI. From the NAS shell you can inspect the same status with:

```bash
curl http://127.0.0.1:8000/api/v1/readiness
```

## 502 Bad Gateway

`API request failed: 502 Bad Gateway` means the Next.js frontend proxy could not reach FastAPI.
Check this from the NAS in `.../boerse-dashboard-web/infra`:

```bash
docker compose --env-file .env.nas -f docker-compose.nas.yml ps
docker compose --env-file .env.nas -f docker-compose.nas.yml logs --tail=120 backend
docker compose --env-file .env.nas -f docker-compose.nas.yml logs --tail=120 frontend
docker compose --env-file .env.nas -f docker-compose.nas.yml exec frontend wget -qO- http://backend:8000/api/v1/health
```

Expected frontend env values are provided by `docker-compose.nas.yml`:

```bash
API_INTERNAL_BASE_URL=http://backend:8000
NEXT_PUBLIC_API_BASE_URL=/api/v1
```

Do not set `API_INTERNAL_BASE_URL` to `http://127.0.0.1:8000` inside the frontend container. Inside
Docker, `127.0.0.1` would point to the frontend container itself, not the backend service.
If `.env.nas` still contains older `API_INTERNAL_BASE_URL` or `NEXT_PUBLIC_API_BASE_URL` lines, remove
them; the compose file now owns those non-secret defaults.

Prefer the web setup page for runtime integration secrets:

1. Open `http://NAS-IP-ODER-HOSTNAME:3000/setup`.
2. In `Konfiguration & Secrets`, enter `SEC_USER_AGENT`, optional `FMP_API_KEY`, optional
   Pushover credentials, Security/Basic-Auth values, or an optional Neon/Postgres URL.
3. Use the field-level `Testen` button before saving. For Neon, this runs a real database
   connection test from the backend container.
4. Click `Speichern`.

Backend and worker read SEC/FMP/Pushover values from Postgres; the setup flow also mirrors editable
runtime secrets into the generated runtime env file. No `.env.nas` edit or worker restart is needed
for those runtime-applied values during normal operation. Security/Basic Auth and Neon/Postgres use
the same setup flow, but they apply after the affected containers restart because Next.js and
SQLAlchemy read those values at process start.

As an environment fallback, set `SEC_USER_AGENT` before running real 13F/SEC jobs:

```bash
SEC_USER_AGENT=boerse-dashboard-web your-email@example.com
```

This is not a secret, but it should contain a real contact email. Without it, the worker fails the
13F job before making SEC requests.
On Synology, this belongs in `/volume1/docker/boerse-dashboard-web/infra/.env.nas`. After editing it,
recreate the containers that read the variable:

```bash
cd /volume1/docker/boerse-dashboard-web/infra
docker compose --env-file .env.nas -f docker-compose.nas.yml up -d --force-recreate frontend worker report-worker interactive-worker monitor scheduler backend
```

Saving a Neon URL only stores and tests the candidate. It does not switch the app. Use the
**Datenbank-Ziel** controls in `/setup`:

1. Click **Neon verwenden** or **Lokale Postgres verwenden**. The backend first runs
   `alembic upgrade head` against the selected target; the target is not changed if migration fails.
2. Click **Dienste neu starten**.

The button restarts `worker`, `report-worker`, the bounded `interactive-worker`, the dedicated `monitor`, `scheduler`, `frontend` and then `backend` through the Docker socket. This replaces
running the following command manually for normal runtime database switches:

```bash
docker compose --env-file .env.nas -f docker-compose.nas.yml up -d --force-recreate frontend worker report-worker interactive-worker monitor scheduler backend
```

For Neon/Postgres and Security/Basic Auth, the setup screen writes `/app/runtime/runtime.env` into
the persistent `backend_runtime` volume. Backend, worker, report worker, interactive worker, monitor, scheduler and frontend mount that file so
saved runtime settings survive normal container pulls/recreates. A switch to an empty Neon database
can still require re-entering values because the active database is the source of truth.

The restart button needs Docker socket access. In `docker-compose.nas.yml` the backend mounts
`/var/run/docker.sock` and `NAS_CONTROL_ENABLED=1` by default. Disable it with
`NAS_CONTROL_ENABLED=0` if you prefer to run the compose command manually.

Redis and image/deployment values remain Compose defaults and are intentionally not shown in setup.

## Updates

Use Synology Task Scheduler to run:

```bash
git -C /volume1/docker/boerse-dashboard-web pull --ff-only
cd /volume1/docker/boerse-dashboard-web/infra
./update-nas.sh
```

The Git update is required when Compose gains a service such as `report-worker`. The update script
pulls GHCR images, runs Alembic migrations and restarts services without deleting volumes. Confirm
that `docker compose --env-file .env.nas -f docker-compose.nas.yml ps report-worker` shows a running
worker after the first update, then watch `/api/v1/jobs/report-work` to verify that the due count
falls over time. A low due count means the worker has caught up with scheduled checks; it does
not mean every ticker has complete statement history. Check `current` and `waiting_source`
counts separately.
The Jobs page offers **Fehlende Daten als CSV exportieren**. It lists every
report-work ticker with a confirmed missing statement history, beta, or price
coverage, including the field, available versus required periods/days, the
provider reason, and the next check. Pending first checks are included only
when their stored inputs are already incomplete. Provider counters on the page
cover the current UTC day and show the live response time. The SEC archive date
is the last successful download; the scheduler tries again daily at 10:30
Europe/Berlin, keeping the previous valid archive if that download fails.
When a price import supplies at least 50 usable trading days for an assessment,
or at least 91 aligned stock/SPY days for a waiting beta, the price stage brings
that report check forward. Other missing-source checks retain their backoff; a
new price bar alone does not trigger another SEC, Yahoo statement, or FMP fetch.
Each `refresh_report_data` job result reports `processed`, `completed`, `changed`,
`waiting_source`, and `failed`. `completed` measures work that actually left the
waiting state; repeated checks with no new data are visible separately.
Migration `0010_job_heartbeat` lets the app recognize abandoned worker jobs. Queued jobs without a
heartbeat for 30 minutes and running jobs without a heartbeat for 90 minutes are marked failed and
no longer block a new refresh after a NAS/worker restart.
Run a database backup before major updates:

```bash
cd /volume1/docker/boerse-dashboard-web/infra
./backup-postgres.sh
./update-nas.sh
```

## Historical Trade Journal

The journal combines buys, additions and sales in one execution list (20 entries per page).
Opening an execution shows a modal with the complete position cycle and links to each execution's
historical context. FIFO allocations display both purchase and sale dates.

`update-nas.sh` also reconstructs journal stock and market contexts. This writes new immutable,
fingerprinted versions; broker facts, notes and earlier contexts are preserved. Repeat runs with
unchanged inputs write no duplicate versions. The job uses the previous US trading session and
never reads current prices for a past execution. Technical/chart scores use today's configured
rules applied to historical bars. Fundamentals are used only when the stored snapshot was created
and last updated before the cutoff; publication timing remains explicitly qualified. Missing
fundamentals leave the overall score unavailable rather than manufacturing a neutral score.
Historical market warnings use the stored breadth/volatility/margin-debt inputs and the same
thresholds as the current market classifier. Additional index warnings are computed from dated
index bars and displayed separately. The **Historie ergänzen** button runs the same reconstruction.

## Start After NAS Reboot

The Compose services use `restart: unless-stopped`, but Synology can still leave a Compose project
stopped after a DSM restart, especially if Container Manager starts later than the network or the
containers were stopped before shutdown. If `docker compose ps` shows no running services after a
reboot, start them with:

```bash
cd /volume1/docker/boerse-dashboard-web/infra
./start-nas.sh
```

For unattended restarts, create a Synology **Task Scheduler** task:

1. Open **Control Panel > Task Scheduler > Create > Triggered Task > User-defined script**.
2. Run as `root`.
3. Event: **Boot-up**.
4. User-defined script:

```bash
sleep 120
/bin/sh /volume1/docker/boerse-dashboard-web/infra/start-nas.sh
```

`start-nas.sh` waits for Docker to be ready and then runs `docker compose up -d`. It does not pull
new images, run migrations or delete volumes. Keep `update-nas.sh` for deliberate app updates.

Quick checks after reboot:

```bash
cd /volume1/docker/boerse-dashboard-web/infra
docker compose --env-file .env.nas -f docker-compose.nas.yml ps
curl -I http://127.0.0.1:3000/market
```

`HTTP/1.1 200 OK` means the frontend is reachable on the NAS host. If the browser still shows an old
Next.js error after a deployment or restart, use a hard refresh because the browser can briefly hold
stale RSC/client assets from the previous image.

## Rollback

Images are published only under the full commit SHA of a successful CI release. To roll back:

```bash
vi .env.nas
# set IMAGE_TAG=<commit-sha>
docker compose --env-file .env.nas -f docker-compose.nas.yml pull
docker compose --env-file .env.nas -f docker-compose.nas.yml up -d
```

Database downgrades are not automatic. Restore a Postgres backup if the rollback crosses an incompatible migration.

## Backups

Back up Postgres before major updates or before testing a new migration:

```bash
cd /volume1/docker/boerse-dashboard-web/infra
./backup-postgres.sh
```

The script writes `./backups/boerse-dashboard-postgres-<timestamp>.dump` plus a SHA-256 checksum
when the host has `sha256sum` or `shasum`. It uses `pg_dump --format=custom` and does not stop
containers or delete volumes.

For Synology Hyper Backup, include the Docker project directory and the Docker volume location used by Container Manager.

## Restore Test / Disaster Restore

Restore is intentionally guarded because it overwrites database objects. Stop app services, restore
the dump, run migrations and restart services with:

```bash
cd /volume1/docker/boerse-dashboard-web/infra
RESTORE_CONFIRM=I_UNDERSTAND_THIS_OVERWRITES_DATABASE ./restore-postgres.sh ./backups/boerse-dashboard-postgres-YYYYMMDDTHHMMSSZ.dump
```

The restore script does not remove Docker volumes. It supports the custom `.dump` files created by
`backup-postgres.sh` and plain `.sql` files. For a rollback to a specific image plus database state,
set `IMAGE_TAG=<commit-sha>` in `.env.nas`, run the restore command, then run `./update-nas.sh`.

## Pause Worker Or Scheduler

```bash
docker compose --env-file .env.nas -f docker-compose.nas.yml stop worker
docker compose --env-file .env.nas -f docker-compose.nas.yml stop interactive-worker
docker compose --env-file .env.nas -f docker-compose.nas.yml stop monitor
docker compose --env-file .env.nas -f docker-compose.nas.yml stop scheduler
```

The frontend and backend continue to run. The Jobs page will still show stored job state.

## Logs

```bash
docker compose --env-file .env.nas -f docker-compose.nas.yml logs -f backend
docker compose --env-file .env.nas -f docker-compose.nas.yml logs -f worker
docker compose --env-file .env.nas -f docker-compose.nas.yml logs -f interactive-worker
docker compose --env-file .env.nas -f docker-compose.nas.yml logs -f monitor
docker compose --env-file .env.nas -f docker-compose.nas.yml logs -f scheduler
```

## Private Dashboard Access

The normal NAS URL is:

```text
http://NAS-IP-ODER-HOSTNAME:3000
```

The browser receives a Basic Auth challenge from the Next.js frontend when `APP_AUTH_ENABLED=1`.
Bootstrap credentials can be set in `.env.nas` for the first start:

```bash
APP_AUTH_USER=...
APP_AUTH_PASSWORD=...
```

After the first start, change them in `/setup` under **Konfiguration & Secrets > Security**,
save, then click **Dienste neu starten**. The Security section is collapsed by default.

The FastAPI backend still runs on port `8000` for container health checks and local diagnostics, but
it is bound to `127.0.0.1` by default. That keeps personal depot, settings and job APIs behind the
frontend route `/api/v1`.
The backend also has an optional in-memory rate limit controlled by:

```bash
API_RATE_LIMIT_ENABLED=1
API_RATE_LIMIT_REQUESTS=240
API_RATE_LIMIT_WINDOW_SECONDS=60
API_ACCESS_LOG_ENABLED=1
```

## NAS Performance Rules

- Update the NAS checkout before running `infra/update-nas.sh`: its Compose file starts the dedicated
  `report-worker` and enables routing from the scheduler to the `reports` queue. An older Compose
  file keeps report dispatch on the default queue so an image-only update does not strand work.
- `waiting_source` means the current check has no sufficient data yet; it is not a worker failure.
  The result includes a precise `reason_code`: `waiting_sec_data`, `waiting_yahoo_data`,
  `waiting_fmp_fallback`, `unsupported_taxonomy`, `missing_history`, `rate_limited` or
  `provider_error`. Tracked positions and new report events retry promptly, while untracked
  universe gaps back off over 1, 3, 7 and 14 days. New filings requeue immediately. A 429 does
  not erase existing history or imply permanent absence of financial data.
- Keep `WORKER_CONCURRENCY=1` for market jobs. The separate report worker defaults to `REPORT_WORKER_CONCURRENCY=2`; raise it only after checking provider throttling and NAS memory usage.
- Keep the ATR monitor on its dedicated `monitor` queue. It uses one batched Yahoo request per
  minute during the weekday monitoring window and does not execute the full Sell Engine.
- Keep the single-stock `interactive-worker` at concurrency 1. It may overlap a full refresh, but only for one explicitly requested ticker.
- Do not run multiple full refresh jobs in parallel; the API rejects a second active heavy job.
- Keep 13F jobs freshness-gated. Smart Refresh starts them only when missing/stale; the monthly
  schedule remains a backup because the SEC artefacts are large.
- Price refreshes must stay incremental; full backfills belong in a planned maintenance window.
- Redis is capped with `REDIS_MAXMEMORY` and `noeviction`. Broker entries and beta locks must not
  be evicted. At capacity, beta admission fails closed; inspect memory before increasing limits.
- API endpoints should return prepared snapshots from Postgres/cache, not live Pandas recomputes.
- Worker logs and backend cache use separate volumes and can be pruned independently of Postgres.
- The SEC Company Facts bulk ZIP lives in the shared `backend_cache` volume at
  `/app/.cache/sec_companyfacts/companyfacts.zip`. The daily 10:30 Berlin task downloads to a
  temporary file, validates it and atomically replaces the old ZIP. Keep free space for two
  copies during download. If the download fails, the old archive remains usable. The scheduler
  only dispatches and therefore does not need the cache volume; the report worker and ordinary
  worker both mount it. Multiple workers coordinate via a file lock and Redis rate guard.
- `GET /api/v1/jobs/report-work` exposes cache status and today's provider counters. A normal
  run with complete local/SEC history should show zero FMP requests for those stocks; Yahoo and
  FMP are only used for gaps. The estimate/actual earnings columns remain optional and are not
  required for rankings or buy decisions.

## Immutable releases and recovery checks

Images are published only after the `ci` workflow succeeds for a push to `main`.
Set `IMAGE_TAG` in `.env.nas` to that exact 40-character commit SHA and wait for
both backend and frontend images from `docker-publish`. `update-nas.sh` rejects
mutable tags such as `latest`. Preserve the previous SHA and configuration in a
protected backup directory before updating. Do not replace private credentials,
Beta settings or runtime configuration while changing the image revision.

`backup-postgres.sh` uses restrictive file permissions, checks the custom archive
catalogue and records its SHA256/check time for `/jobs`. An archive check is not a
full restore test. `restore-postgres.sh` still requires explicit destructive
restore confirmation, stops all eight application services and aborts if stopping
fails or a service remains running. PostgreSQL and Redis volumes are preserved by
normal updates. Test restores against a separate disposable database before an
actual recovery.

Private browser writes require the same public origin and have a 16 MiB request
limit. If a reverse proxy rewrites the Host header, set `APP_PUBLIC_ORIGIN` in the
private frontend environment to the exact public origin. Keep the backend port
bound to loopback. Public access should terminate TLS and limit failed logins at
the reverse proxy; do not expose the Docker socket or backend port externally.
