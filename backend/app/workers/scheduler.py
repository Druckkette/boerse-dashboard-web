from __future__ import annotations

from celery.schedules import crontab

from app.domain.market.constants import MARKET_INDEX_TICKERS, MARKET_INDEX_FALLBACK_TICKERS
from app.workers.archive_schedule import WINDOWS


def _archive_time(name):
    hour, minute, weekdays = WINDOWS[name]
    return crontab(hour=hour, minute=minute, day_of_week=weekdays)




SMART_REFRESH_PAYLOAD = {
    "mode": "scheduled",
    "source": "scheduler",
    "range": "6m",
    "initial_range": "2y",
    "incremental_prices": True,
    "price_provider_timeout_seconds": 15,
    "price_action_max_seconds": 7200,
    "price_batch_size": 50,
    "price_overlap_days": 1,
    "universe": "us_common_stocks",
    "limit_universe": 10000,
    "breadth_lookback_days": 550,
    "rs_lookback_days": 430,
    "benchmark_ticker": "SPY",
    "include_position_monitor": True,
    "include_fundamentals": True,
    "include_sec13f": True,
    "fundamental_universe": "all",
    "fundamental_limit": 10000,
    "fundamental_max_refresh_count": 250,
    "fundamental_freshness_days": 14,
    "incremental_fundamentals": True,
    "fundamental_action_max_seconds": 2700,
    "sec13f_universe": "us_common_stocks",
    "sec13f_limit_universe": 10000,
    "sec13f_dataset_count": 2,
}


def get_beat_schedule() -> dict:
    """Central Celery Beat schedule.

    NAS defaults are intentionally conservative. 13F refreshes are freshness-gated
    in Smart Refresh and also run monthly as a backup because SEC artefacts are large.
    """
    return {
        "publish-pending-shortlist": {"task": "refresh_pending_shortlist", "schedule": 180.0, "options": {"expires": 150, "queue": "interactive"}},
        "reconcile-stale-jobs": {"task": "reconcile_jobs", "schedule": 300.0, "options": {"expires": 240, "queue": "interactive"}},
        "position-notification-delivery": {
            "task": "flush_position_notifications",
            "schedule": 60.0,
            "options": {"expires": 50, "queue": "monitor"},
        },
        "market-indices-five-minutes": {
            "task": "refresh_market_indices",
            "schedule": 300.0,
            "options": {"expires": 240, "queue": "interactive"},
        },
        "workspace-alert-check": {
            "task": "check_workspace_alerts",
            "schedule": 300.0,
            "options": {"expires": 240},
        },
        "archive-portfolio-prices-after-close": {
            "task": "archive_portfolio_prices",
            "schedule": _archive_time("after_close"),
            "args": (None, {"source": "scheduler", "window": "after_close"}),
            "options": {"expires": 6 * 60 * 60},
        },
        "archive-portfolio-prices-next-morning": {
            "task": "archive_portfolio_prices",
            "schedule": _archive_time("next_morning"),
            "args": (None, {"source": "scheduler", "window": "next_morning"}),
            "options": {"expires": 6 * 60 * 60},
        },
        "refresh-sec-companyfacts-bulk-daily": {
            "task": "refresh_sec_companyfacts_bulk",
            "schedule": crontab(hour="10,13", minute=30),
            "options": {"expires": 2 * 60 * 60},
        },
        "compare-historical-sip": {
            "task": "review_sip", "schedule": crontab(hour=7,minute=12),
            "options": {"expires": 3600},
        },
        "prioritize-alpha-statements": {
            "task": "prioritize_alpha", "schedule": crontab(minute="2,17,32,47"),
            "options": {"expires": 300},
        },
        "report-work-dispatch": {
            "task": "refresh_report_data",
            "schedule": 60.0,
            "options": {"expires": 180},
        },
        "sec13f-work-dispatch": {
            "task": "refresh_sec13f_due",
            "schedule": 300.0,
            "options": {"expires": 240},
        },
        "external-rs-after-publication": {
            "task": "refresh_relative_strength",
            "schedule": crontab(hour=7, minute=30, day_of_week="2-6"),
            "args": (None, {"source": "scheduler", "external_only": True}),
            "options": {"expires": 3 * 60 * 60},
        },
        "smart-market-refresh-afternoon": {
            "task": "smart_refresh_market_data",
            "schedule": crontab(hour=16, minute=0, day_of_week="1-5"),
            "args": (None, {**SMART_REFRESH_PAYLOAD, "scheduled_window": "afternoon"}),
            "options": {"expires": 6 * 60 * 60},
        },
        "smart-market-refresh-evening": {
            "task": "smart_refresh_market_data",
            "schedule": crontab(hour=22, minute=30, day_of_week="1-5"),
            "args": (None, {**SMART_REFRESH_PAYLOAD, "scheduled_window": "evening", "skip_portfolio_curve": True}),
            "options": {"expires": 6 * 60 * 60},
        },
        "earnings-calendar-before-afternoon-refresh": {
            "task": "refresh_earnings_calendar",
            "schedule": crontab(hour=15, minute=50, day_of_week="1-5"),
            "args": (None, {"mode": "scheduled", "source": "scheduler"}),
            "options": {"expires": 60 * 60},
        },
        "earnings-calendar-before-evening-refresh": {
            "task": "refresh_earnings_calendar",
            "schedule": crontab(hour=22, minute=20, day_of_week="1-5"),
            "args": (None, {"mode": "scheduled", "source": "scheduler"}),
            "options": {"expires": 60 * 60},
        },
        "smart-market-refresh-afternoon-repair": {
            "task": "smart_refresh_market_data",
            "schedule": crontab(hour=18, minute=45, day_of_week="1-5"),
            "args": (
                None,
                {
                    **SMART_REFRESH_PAYLOAD,
                    "mode": "repair",
                    "scheduled_window": "afternoon_repair",
                    "only_missing_quotes": True,
                },
            ),
            "options": {"expires": 4 * 60 * 60},
        },
        "smart-market-refresh-evening-repair": {
            "task": "smart_refresh_market_data",
            "schedule": crontab(hour=1, minute=15, day_of_week="2-6"),
            "args": (
                None,
                {
                    **SMART_REFRESH_PAYLOAD,
                    "mode": "repair",
                    "scheduled_window": "evening_repair",
                    "only_missing_quotes": True,
                    "skip_portfolio_curve": True,
                },
            ),
            "options": {"expires": 4 * 60 * 60},
        },
        "yahoo-candle-repair-after-close": {
            "task": "refresh_prices",
            "schedule": crontab(hour=0, minute=35, day_of_week="2-6"),
            "args": (None, {
                "source": "scheduler",
                "repair_inconsistent_yahoo": True,
                "limit": 100,
                "range": "1m",
                "incremental": True,
                "price_overlap_days": 7,
            }),
            "options": {"expires": 45 * 60},
        },
        "market-breadth-coverage-next-morning": {
            "task": "smart_refresh_market_data",
            "schedule": crontab(hour=7, minute=15, day_of_week="2-6"),
            "args": (None, {"scope": "market_breadth", "mode": "repair", "source": "scheduler",
                            "scheduled_window": "breadth_morning_repair", "only_missing_quotes": True}),
            "options": {"expires": 60 * 60},
        },
        "yahoo-split-basis-repair-after-close": {
            "task": "refresh_prices",
            "schedule": crontab(hour=0, minute=45, day_of_week="2-6"),
            "args": (None, {"source": "scheduler", "repair_price_basis": True, "limit": 100}),
            "options": {"expires": 60 * 60},
        },
        "market-index-volume-recheck": {
            # Yahoo can revise daily index volume after the 22:30 fetch. Repair
            # jobs skip bars already considered fresh, so re-fetch them explicitly.
            "task": "refresh_prices",
            "schedule": crontab(hour=1, minute=5, day_of_week="2-6"),
            "args": (
                None,
                {
                    "source": "scheduler",
                    "scheduled_window": "index_volume_recheck",
                    "tickers": list(dict.fromkeys([
                        *MARKET_INDEX_TICKERS,
                        *(proxy for proxies in MARKET_INDEX_FALLBACK_TICKERS.values() for proxy in proxies),
                    ])),
                    "include_market_helpers": False,
                    "range": "1m",
                    "incremental": True,
                    "price_overlap_days": 7,
                    "price_provider_timeout_seconds": 20,
                },
            ),
            "options": {"expires": 4 * 60 * 60},
        },
        "position-atr-monitor": {
            "task": "position_atr_monitor",
            "schedule": crontab(minute="*", hour="8-23", day_of_week="1-5"),
            "args": (None, {"mode": "open_positions", "source": "scheduler"}),
            "options": {"expires": 50, "queue": "monitor"},
        },
        "position-atr-monitor-us-after-hours": {
            "task": "position_atr_monitor",
            "schedule": crontab(minute="*", hour="0-1", day_of_week="2-6"),
            "args": (None, {"mode": "open_positions", "source": "scheduler"}),
            "options": {"expires": 50, "queue": "monitor"},
        },
        "refresh-sec13f-archives-daily": {
            "task": "refresh_sec13f",
            "schedule": crontab(hour=3, minute=30),
            "args": (None, {"archive_only": True, "source": "scheduler"}),
            "options": {"expires": 3600, "queue": "reports"},
        },
    }
