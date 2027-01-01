from __future__ import annotations

import os

from celery import Celery

from app.core_config import get_settings
from app.workers.scheduler import get_beat_schedule
from app.workers import queue_health


settings = get_settings()
broker_url = settings.celery_broker_url or settings.redis_url
result_backend = settings.celery_result_backend or settings.redis_url
task_time_limit = max(60 * 60, int(settings.celery_task_time_limit_seconds))
task_soft_time_limit = max(60, min(int(settings.celery_task_soft_time_limit_seconds), task_time_limit - 60))
visibility_timeout = max(task_time_limit + 60 * 60, int(settings.celery_visibility_timeout_seconds))
report_queue = "reports" if os.environ.get("REPORT_WORKER_ENABLED", "").lower() in {"1", "true", "yes", "on"} else "default"

celery_app = Celery("boerse_dashboard_web", broker=broker_url, backend=result_backend)
celery_app.conf.update(
    timezone="Europe/Berlin",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    worker_disable_rate_limits=settings.worker_disable_rate_limits,
    task_time_limit=task_time_limit,
    task_soft_time_limit=task_soft_time_limit,
    result_expires=60 * 60 * 24,
    broker_transport_options={"visibility_timeout": visibility_timeout},
    result_backend_transport_options={"visibility_timeout": visibility_timeout},
    visibility_timeout=visibility_timeout,
    broker_connection_retry_on_startup=True,
    task_default_queue="default",
    task_routes={
        "review_sip": {"queue": report_queue},
        "prioritize_alpha": {"queue": report_queue},
        "refresh_report_data": {"queue": report_queue},
        "refresh_sec13f_due": {"queue": report_queue},
        "reclassify_report_history": {"queue": report_queue},
        "refresh_sec_companyfacts_bulk": {"queue": report_queue},
        "position_atr_monitor": {"queue": "monitor"},
        "flush_position_notifications": {"queue": "monitor"},
        "check_workspace_alerts": {"queue": "monitor"},
        "pushover_test": {"queue": "monitor"},
        "refresh_stock_detail": {"queue": "interactive"},
        "refresh_market_indices": {"queue": "interactive"},
        "archive_portfolio_prices": {"queue": "interactive"},
    },
    imports=(
        "app.workers.tasks.reconcile_jobs",
        "app.workers.tasks.scan_chart_patterns",
        "app.workers.tasks.check_workspace_alerts",
        "app.workers.tasks.refresh_report_data",
        "app.workers.tasks.reclassify_report_history",
        "app.workers.tasks.refresh_sec_companyfacts_bulk",
        "app.workers.tasks.smart_refresh_market_data",
        "app.workers.tasks.bootstrap_market_data",
        "app.workers.tasks.refresh_prices",
        "app.workers.tasks.refresh_market_indices",
        "app.workers.tasks.archive_portfolio_prices",
        "app.workers.tasks.refresh_breadth",
        "app.workers.tasks.refresh_relative_strength",
        "app.workers.tasks.refresh_stock_assessments",
        "app.workers.tasks.refresh_industry_group_rs",
        "app.workers.tasks.refresh_fundamentals",
        "app.workers.tasks.refresh_earnings_calendar",
        "app.workers.tasks.refresh_stock_detail",
        "app.workers.tasks.refresh_universe",
        "app.workers.tasks.industry_groups",
        "app.workers.tasks.refresh_sec13f",
        "app.workers.tasks.position_atr_monitor",
        "app.workers.tasks.flush_position_notifications",
        "app.workers.tasks.pushover_test",
        "app.workers.tasks.yahoo_symbol_diagnostics",
        "app.workers.tasks.backfill_trade_journal_contexts",
    ),
)

if settings.scheduler_enabled:
    celery_app.conf.beat_schedule = get_beat_schedule()

queue_health.install()
