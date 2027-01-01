# boerse-dashboard-web

For the shared Mac mini dashboard, see [deployment and role checks](infra/mini/README.md) and [personal accounts](docs/mitglieder-beta.md). Use the shared release script for the dashboard and all workers. The local development stack below is separate.

The old Streamlit repository remains a read-only reference for business logic, data models, rules and tests. This repository is a separate target architecture: Next.js frontend, FastAPI backend, Postgres, Redis and isolated worker processes. There is intentionally no Streamlit dependency here.

## Goal

The new app is built for a fast trading and portfolio workflow:

- React UI updates instantly for small settings.
- Backend endpoints return JSON with stable contracts.
- Heavy market refreshes, RS ratings, yfinance loads, SEC/13F work and ATR monitoring run in workers.
- Docker Compose can run locally and later on a Synology NAS or Hetzner host.

## Local Start

```bash
cp .env.example .env
docker compose -f infra/docker-compose.yml up --build
```

Frontend: `http://localhost:3000`

Backend: `http://localhost:8000`

OpenAPI: `http://localhost:8000/docs`

Watchlists, Einstiegsplanung, Alarmzentrale, Kalender, Performance und zusätzliche Depots: [Dokumentation des professionellen Arbeitsbereichs](docs/professional-workspace.md).

Readiness: `http://localhost:8000/api/v1/readiness`

The frontend uses the same-origin API path `/api/v1` and proxies requests to the FastAPI container.
For local development, auth is disabled by default through `APP_AUTH_ENABLED=0`.

Run migrations explicitly when using a fresh Postgres volume:

```bash
docker compose -f infra/docker-compose.yml --profile migrate run --rm migrate
```

## Development Without Docker

Backend:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install --require-hashes -r requirements-dev.lock
pip install --no-deps -e .
uvicorn app.main:app --reload
```

Frontend:

```bash
cd frontend
npm install
npm run dev
```

Worker:

```bash
cd backend
source .venv/bin/activate
celery -A app.workers.celery_app.celery_app worker --loglevel=INFO --concurrency=1
```

Scheduler:

```bash
cd backend
source .venv/bin/activate
celery -A app.workers.celery_app.celery_app beat --loglevel=INFO
```

## NAS Target

`infra/docker-compose.nas.yml` is prepared for GHCR images:

- `ghcr.io/druckkette/boerse-dashboard-web-backend:<release-sha>`
- `ghcr.io/druckkette/boerse-dashboard-web-frontend:<release-sha>`

Main worker, parallel report worker, bounded interactive stock worker, dedicated ATR monitor, scheduler and migrations use the same backend image. Copy `infra/.env.nas.example` to
`infra/.env.nas`, set secrets and run:

```bash
cd infra
# Set IMAGE_TAG in .env.nas to the full SHA of a successful docker-publish run.
./update-nas.sh
```

Use a private `.env` on the NAS for the first bootstrap values. Do not commit secrets.
Enable the private dashboard gate initially with `APP_AUTH_ENABLED=1`, `APP_AUTH_USER` and
`APP_AUTH_PASSWORD`; after the first start these Security values can be changed in `/setup` without
manually editing `.env.nas`. The frontend should stay the public entry point; the backend port binds
to `127.0.0.1` by default and is only meant for local NAS/container access.
Keep `API_RATE_LIMIT_ENABLED=1` on NAS unless you are debugging locally. The default
`API_RATE_LIMIT_REQUESTS=240` per `API_RATE_LIMIT_WINDOW_SECONDS=60` is intended as a guardrail for
direct backend access while leaving normal dashboard polling usable.
Set `API_ACCESS_LOG_ENABLED=1` on NAS to emit compact JSON request logs with `request_id`, path,
status and duration. Every API response also includes an `X-Request-ID` header.
The Settings page shows a non-blocking system status for Postgres, Alembic migrations and Redis.
The same diagnostic is available at `/api/v1/readiness` for local NAS checks.
For Pushover alerts, set `PUSHOVER_USER_KEY` and `PUSHOVER_APP_TOKEN` in `.env.nas`; the Settings
page only shows whether those env vars are configured and can start a non-blocking test job.
Fundamentals use SEC Company Facts first (US-GAAP and IFRS), then locally calculated growth,
TTM EPS, ROE and margin. Yahoo/yfinance fills missing statements, beta and earnings dates;
FMP is an optional final fallback for missing statement histories or earnings dates. The app
can run with an empty `FMP_API_KEY`.
For real SEC/13F refreshes, set `SEC_USER_AGENT` in `.env.nas` to a project name plus a real contact
email, for example `boerse-dashboard-web name@example.com`.

Detailed NAS operations, backup and rollback notes are in `docs/nas-deployment.md`.
Use `infra/backup-postgres.sh` before major updates; it writes Postgres dumps into
`infra/backups/`, which is ignored by git.
If the Synology NAS has restarted and the dashboard is not reachable, start the existing containers
without pulling images or running migrations:

```bash
cd /volume1/docker/boerse-dashboard-web/infra
./start-nas.sh
```

For unattended restarts, add this command as a root boot task in Synology Task Scheduler:

```bash
sleep 120
/bin/sh /volume1/docker/boerse-dashboard-web/infra/start-nas.sh
```

The later VPS target is prepared in `infra/docker-compose.hetzner.yml` and documented in
`docs/hetzner-deployment.md`; it uses Caddy for HTTPS and keeps FastAPI internal.

## Market Data Bootstrap

After the NAS containers are running, populate the app through the dashboard UI. Open
`http://NAS-IP-ODER-HOSTNAME:3000/setup`. The setup page checks system readiness, portfolio import,
price cache, market breadth, RS ratings and the ATR monitor, then offers the next safe action.
No files have to be placed manually on the NAS; portfolio data is imported through
`/portfolio/imports`.

For operational refreshes open `/jobs` and use the primary assistant actions:

1. **Alles smart aktualisieren** checks system freshness first and runs only the missing
   or stale parts: missing/stale position prices, global market prices, breadth, RS ratings and
   the position monitor where needed. It also checks institutional 13F data and starts the
   SEC refresh only when those quarterly reports are missing or stale.
2. **Alles initialisieren** loads the US common-stock universe, price cache, market breadth,
   RS ratings and the position monitor in one worker job.
3. **Alles aktualisieren** refreshes the same prepared data path without rebuilding the universe.

The older individual jobs remain available under the expert tools section for diagnostics.

The setup and jobs pages store only UI preferences in the browser. The market data itself is stored
in the Postgres Docker volume. You only need to repeat the full bootstrap when the database volume
is empty, after a deliberate reset, or when you want to load a different universe or longer history.
Normal updates should be handled by scheduler/worker jobs. On US trading weekdays the scheduler
runs the smart refresh path at 16:00 and 22:30 Europe/Berlin time. Scheduled runs force the
market-data path so price cache, breadth snapshots and RS ratings are rebuilt instead of being
skipped by a generic age window.

For the NAS, "current" is implemented by data class rather than by reloading every history:

- At 16:00 and 22:30 Europe/Berlin, all members of the stored US universe are checked in yfinance
  batches. Existing symbols use a one-trading-day overlap, so only changed/new bars are upserted.
- Freshness uses the NYSE trading calendar. During an open session the current session is expected;
  before the open, on exchange holidays and weekends the latest completed session is expected.
  Prices require at least 95% universe coverage plus all market helper symbols before dependent
  Breadth/RS snapshots are published.
- Breadth and RS are recomputed completely after the price stage. All rows of an RS run share one
  snapshot date, so rankings never collapse to a partially refreshed subset.
- The RS source in Settings is effective end to end: `computed` derives RS from the current local
  Price Cache; `csv_latest` imports the daily `Fred6725/rs-log` GitHub CSV. Its GitHub update
  timestamp is mapped to the latest completed US trading session. The Mac mini imports that
  revision independently of the price cache at 07:30 Europe/Berlin, Tuesday through Saturday.
  External RS freshness allows one US session of provider lag and requires at least 4,000 dated
  ratings. Local coverage is reported separately as the intersection with the active US universe.
- The US universe is assembled from Nasdaq Trader's `nasdaqlisted.txt` and `otherlisted.txt`.
  `backend/app/data_sources/nasdaq_trader.py` defines the source URLs, and
  `backend/app/services/universes.py` applies the local classification and membership rules.
- At 15:50 and 22:20 the Earnings Calendar is refreshed from Nasdaq's public calendar for the
  rolling next 35 days. If Nasdaq has no usable dates, tracked stocks use Yahoo; FMP is an optional
  final fallback. Stored EPS and revenue estimates are optional and are not required by rankings.
  Fundamentals rotate oldest-first in batches of 250 with a 14-day freshness window. Open portfolio
  positions, watchlist/recent tickers and companies reporting from three days ago through tomorrow
  are forced to the front of the next batch.
  A stock opened in the UI gets a targeted daily fundamentals check and an immediate incremental
  price check.
- At 18:45 and 01:15 a lightweight repair run checks the same quality gates. It does nothing when
  all services are current and otherwise retries only missing or stale stages.
- 13F remains quarterly freshness-gated because SEC filings do not change daily. The next report
  period is required only after the SEC filing deadline (45 days after quarter end), so a valid
  prior-quarter dataset is not incorrectly marked stale before filings are due.
- Expired scheduler messages and worker jobs without a heartbeat are released automatically instead
  of blocking the next scheduled or manual refresh.

Long-running bootstrap jobs are configured for NAS runtimes: Celery has a 48 hour hard task limit
and a 72 hour Redis visibility timeout by default. The bootstrap stores checkpoints in the job
result, so if Redis redelivers the task or the worker is recreated, completed stages such as
Universe, Price Cache and Breadth are skipped instead of starting again at `Price Cache 25/5026`.

`refresh_prices` loads the starter universe plus the Streamlit-compatible market indexes `^GSPC`,
`^IXIC`, `^RUT`, the equal-weight ETFs `RSP`/`QQEW`, and the volatility tickers `SPY`, `^VIX` and
`VXX`. It also loads the SPDR sector ETFs used by `/sectors`. With a custom universe, the UI also
includes the RS benchmark and volatility tickers in the price refresh so market overview and RS
calculations have the required support data.

`/stocks/ratings/rs` and `/stocks/<ticker>/rs` read the persisted `rs_ratings` table. They do not
run yfinance or Pandas recomputes in the click path.

### Industry Group RS

Industry Group RS uses the frozen `industry_groups_v4` taxonomy as a read-only membership layer.
The algorithm version is `industry_group_rs_v3`; daily results are persisted in
`industry_group_rs_snapshots`, and normal UI/API reads use these prepared snapshots.

- Group performance is built from one canonical equal-weight daily index across issuer
  representatives. Each daily cross-section is winsorized at the 5th/95th percentiles before the
  equal-weight mean is compounded. The 21/63/126/252-session returns are derived from that same
  index, so chart and horizon returns use one calculation path. SPY is the default benchmark;
  excess return is group return minus benchmark return.
- Horizon eligibility is aligned to the benchmark's exact trading-session dates. An official
  horizon percentile requires at least five eligible issuer representatives on every session in
  the horizon; a session without any usable group price invalidates the raw horizon return instead
  of silently carrying the group index forward as a zero return.
- Horizon scores are percentile ranks on a 1–100 scale. The composite formula is
  `0.15*RS_1M + 0.25*RS_3M + 0.30*RS_6M + 0.30*RS_12M`. Tied observations share a percentile,
  and tied composite scores share an official rank.
- Issuers are deduplicated by an explicit issuer/company identifier when present, then SEC CIK,
  then normalized company identity (with ISIN/instrument identity as fallbacks). Multiple share
  classes use the representative with the highest 20-session average dollar volume.
  Missing current-session prices are excluded from the affected calculations and are never replaced
  by zero.
- Groups with fewer than five eligible issuers keep raw performance and membership data and receive
  no official group rank. Groups with at least five issuers but insufficient horizon history are
  reported separately as `insufficient_history_groups`. Snapshot history supplies 5-session and
  20-session rank/RS momentum.
- Member ranking and the Top 3 reuse persisted `stock_assessment_snapshots` ordering. Top-3
  display candidates additionally require a current close and an assessment snapshot, so a missing
  price cannot surface as the group's headline stock. Industry Group RS does not add a bonus or
  malus to the stock score.
- Smart Refresh recalculates the group layer after stock assessments. The standalone
  `refresh_industry_group_rs` job supports up to 252 sessions of backfill with the same engine.
- Read endpoints are `/api/v1/industry-groups/rs/rankings`,
  `/api/v1/industry-groups/rs/<group_code>`,
  `/api/v1/industry-groups/rs/<group_code>/members`,
  `/api/v1/industry-groups/stock-context/<ticker>`, and
  `/api/v1/industry-groups/rs/diagnostics`. Page loads make no external market-data calls.

`/market/overview` and `/market/breadth` read prepared database snapshots. If no snapshots exist
yet, they return explicit missing-data states rather than blocking the UI.

The dedicated ATR monitor loads all open position quotes in one Yahoo intraday batch every minute
on trading days from 08:00 through 02:00 Europe/Berlin, including the US after-hours session. It compares the live quote with the configured
reference and cached ATR without running the full Sell Engine. The separate `monitor` queue remains
responsive while price, fundamentals or 13F jobs occupy the main NAS worker. Per-MA routing,
confirmed recoveries, repeat limits, grouped delivery and scheduled summaries are configurable in
Settings. Durable queued alerts advance detector state; failed provider calls are retried with
backoff. See [notification settings and delivery behavior](docs/notifications.md).
Completed scheduler checks are hidden from the normal job history and pruned to the latest runs so
the one-minute cadence neither obscures manual jobs nor grows the NAS database without bounds.
After a monitor run, `/sell-monitor` reads the precomputed ranking snapshot from Postgres and only
falls back to live Sell-Engine evaluation when no snapshot exists yet.

The 13F/SEC job downloads official SEC Form-13F quarterly data sets in the worker, caches ZIP files
under the backend cache volume and persists aggregate ticker trends. It requires `SEC_USER_AGENT`.
Smart Refresh now checks the 13F freshness state automatically and runs the job when reports are
missing or older than the quarterly freshness window; the monthly scheduler entry remains as a
backup. The preferred configuration path is
`/setup` > `Konfiguration & Secrets`: enter `SEC_USER_AGENT` there and the backend/worker will read it
from Postgres without editing `.env.nas`.

As a fallback, set it in `/volume1/docker/boerse-dashboard-web/infra/.env.nas`:

```bash
SEC_USER_AGENT=boerse-dashboard-web name@example.com
```

After changing `.env.nas`, recreate the affected services so the new environment is loaded:

```bash
cd /volume1/docker/boerse-dashboard-web/infra
docker compose --env-file .env.nas -f docker-compose.nas.yml up -d --force-recreate frontend worker report-worker interactive-worker monitor scheduler backend
```

FMP, Pushover, Security/Basic Auth and Neon/Postgres credentials can also be entered and tested in `/setup`.
Saving the Neon URL does not switch the running database. Use the database target controls to choose
between local Postgres and Neon, then click **Dienste neu starten** so `frontend`, `backend`,
`worker`, `report-worker`, `interactive-worker`, `monitor` and `scheduler` reload the generated runtime env file. General Compose defaults such as Redis stay
hard-coded in the repository and are not shown as setup fields.

The Fundamentals job reads the shared SEC `companyfacts.zip` archive, then live Company Facts for
new filings or missing CIKs. SEC values are merged with existing history; growth, acceleration,
TTM EPS, ROE and margin are calculated locally. Yahoo fills gaps. FMP statement calls occur only
when applicable history, net income or equity still cannot be sourced. Funds, SPACs and structured
securities skip operating-company statement checks; foreign filers require annual histories but
not US-style quarterly histories. FMP growth, ratios, beta
profile and per-ticker earnings calls are no longer part of the normal flow. `FMP_API_KEY` is
optional and belongs only in `.env.nas` or a private `.env`.

The `refresh_sec_companyfacts_bulk` task runs daily at 10:30 Europe/Berlin. It downloads once per
shared cache volume, validates the archive and atomically replaces the old copy. A failed download
keeps the previous valid copy. `BACKEND_CACHE_DIR` defaults to `/app/.cache` in Docker; the
`backend_cache` named volume is shared by backend and workers. Keep enough free space for both
the existing and incoming archive during replacement. The SEC request gate uses shared Redis and
allows at most five requests per second across workers. A 429/403 starts a shared cooldown.

`GET /api/v1/jobs/report-work` and the Berichtspflege panel show the SEC cache timestamp and
daily provider counters (`sec_requests`, `sec_bulk_downloads`, `yahoo_requests`, `fmp_requests`,
429 counts, cache hits, fallbacks and skipped potential statement requests by instrument type). Each fundamentals job also records provider usage. Counts
describe provider operations attempted; yfinance may issue more than one HTTP request internally.

After deploying the classification change, run the one-time, restartable backfill inside the
backend container (from `infra/`):

```sh
docker compose --env-file .env.nas -f docker-compose.nas.yml exec backend python -m app.services.report_reclassification
```

It prints before/after cause counts. The backfill reads the two Nasdaq Trader bulk listings and
one SEC ticker index, then inspects the existing local SEC Companyfacts archive; it makes no
per-ticker SEC, Yahoo or FMP requests. Mature operating companies with complete annual data and missing quarterly data
are queued for a separate SEC-only diagnosis. The report CSV keeps informational rows for funds,
SPACs and foreign reporting structures, with their cause and next action.
For ambiguous blank-check registrants, `verify_sec_sic(ticker)` in
`app.services.report_reclassification` checks the already mapped CIK against
official SEC submissions and persists SIC 6770 as SPAC evidence. Repeating
that check after a corporate action can update the SIC without relying on a
similar company name.

The same jobs can still be started through `POST /api/v1/jobs` for automation, but manual NAS
operation should use the dashboard.

## Portfolio Import

Open `http://NAS-IP-ODER-HOSTNAME:3000/portfolio/imports` and import a CSV position snapshot.
The CSV is selected or dropped in the browser and sent to the backend API; no file has to be copied
to a NAS folder. Preview and persistence are separate actions.

After saving, `/portfolio` reads the imported positions from Postgres and `/sell-monitor` uses those
positions for ranking. The built-in demo portfolio is only used while the database has no imported
open positions.

Required columns:

- `Ticker`
- `Shares`
- `Entry_Price`

Optional columns:

- `Name`
- `Current_Price`
- `Currency`
- `Buy_Date`
- `Broker`
- `Account`
- `Note`

German aliases such as `Stück`, `Einstandskurs`, `Währung` and `Kaufdatum` are accepted. If
`Current_Price` is present, it is stored as a `portfolio_import` price bar so the portfolio view can
show a realistic valuation before the next yfinance refresh.

## GHCR Publishing

`.github/workflows/docker-publish.yml` publishes on push to `main`:

- `ghcr.io/<owner>/boerse-dashboard-web-backend:<release-sha>`
- `ghcr.io/<owner>/boerse-dashboard-web-backend:<commit-sha>`
- `ghcr.io/<owner>/boerse-dashboard-web-frontend:<release-sha>`
- `ghcr.io/<owner>/boerse-dashboard-web-frontend:<commit-sha>`

Repository settings required:

- Actions permission to read contents and write packages.
- Workflow permission `packages: write` is declared in the workflow.
- For private GHCR packages, the NAS needs `docker login ghcr.io` with a token that has `read:packages`.

## Private Access

The NAS deployment uses a lightweight Basic Auth gate in the Next.js frontend. Set these values in
the private NAS environment file for the first start, then manage them under `/setup` in the
collapsible **Security** section:

- `APP_AUTH_ENABLED=1`
- `APP_AUTH_USER=<your-user>`
- `APP_AUTH_PASSWORD=<long-random-password>`
- `API_RATE_LIMIT_ENABLED=1`
- `API_RATE_LIMIT_REQUESTS=240`
- `API_RATE_LIMIT_WINDOW_SECONDS=60`
- `API_ACCESS_LOG_ENABLED=1`

Normal browser traffic should go to `http://NAS-IP-ODER-HOSTNAME:3000`. The frontend serves pages and
forwards `/api/v1/*` to the internal FastAPI service. On NAS, these proxy values are set centrally
in `infra/docker-compose.nas.yml`; `.env.nas` should not override `API_INTERNAL_BASE_URL` or
`NEXT_PUBLIC_API_BASE_URL`. Keep `BACKEND_BIND=127.0.0.1` unless you intentionally need temporary
direct access to `http://NAS-IP:8000/docs`.

## Why UI And Jobs Are Separate

Streamlit reruns the app after widget changes, which can block the entire UI if a click triggers data loading or recalculation. This scaffold separates concerns:

- Frontend state handles immediate interactions.
- API requests are short and return cached or precomputed JSON.
- Long-running market and portfolio calculations run in worker containers.
- Job status is exposed through `/api/v1/jobs`.

This prevents small controls, such as ATR threshold changes, from starting a full data refresh or blocking the screen.

## NAS Performance Guardrails

The private **Chartanalyse** area scans cached stock prices for five chapter-4.2
base patterns, opens annotated charts and stores adjustable pattern parameters.
The feature is active on the NAS. See [chart analysis and validation status](docs/chart-analysis.md)
and the [published-example comparison](docs/chart-analysis-internet-validation.md).
The detector provides a geometric shortlist; published examples can remain undetected.

The full-universe stock assessment and filtered CSV best-list export are available under
**Aktien > Aktienbewertung Ranking**. See [stock screening](docs/stock-screening.md)
for data coverage, incremental reuse, worker limits and API details.

- `WORKER_CONCURRENCY=1` is the default for market jobs. The separate report worker defaults to two processes and groups due stock assessments in batches of up to 40.
- The lightweight `monitor` worker uses a separate queue and Celery `solo` pool with concurrency 1.
- Single-stock refreshes use the separate `interactive` queue with concurrency 1, so they can run during a full market refresh without starting a second full-universe job.
- The Jobs API rejects a second active heavy job.
- SEC/13F jobs are freshness-gated in Smart Refresh and also scheduled monthly as a backup.
- Smart refresh checks freshness first and only runs the required price, breadth, RS, 13F and monitor steps.
- Redis uses a memory cap in Compose.
- API endpoints should read prepared snapshots, not run live Pandas recomputes.
