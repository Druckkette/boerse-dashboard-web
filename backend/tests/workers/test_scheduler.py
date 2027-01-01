from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.workers.celery_app import celery_app
from app.workers.scheduler import get_beat_schedule


def test_celery_beat_uses_german_market_update_timezone() -> None:
    assert celery_app.conf.timezone == "Europe/Berlin"


def test_external_rs_has_a_morning_import_independent_of_price_jobs() -> None:
    job = get_beat_schedule()["external-rs-after-publication"]
    schedule = job["schedule"]
    assert (schedule._orig_hour, schedule._orig_minute, schedule._orig_day_of_week) == (7, 30, "2-6")
    assert job["task"] == "refresh_relative_strength"
    assert job["args"][1]["external_only"] is True


def test_notification_flush_runs_independently_of_price_fetch_hours():
    entry = get_beat_schedule()["position-notification-delivery"]
    assert entry["task"] == "flush_position_notifications"
    assert entry["schedule"] == 60.0
    assert entry["options"] == {"expires": 50, "queue": "monitor"}
    assert "app.workers.tasks.flush_position_notifications" in celery_app.conf.imports


def test_daily_portfolio_capture_is_independent_and_rechecks_friday_on_saturday():
    schedule = get_beat_schedule()
    close = schedule["archive-portfolio-prices-after-close"]
    morning = schedule["archive-portfolio-prices-next-morning"]
    assert close["task"] == morning["task"] == "archive_portfolio_prices"
    assert (close["schedule"]._orig_hour, close["schedule"]._orig_minute, close["schedule"]._orig_day_of_week) == (22, 40, "1-5")
    assert (morning["schedule"]._orig_hour, morning["schedule"]._orig_minute, morning["schedule"]._orig_day_of_week) == (6, 15, "2-6")
    assert celery_app.amqp.router.route({}, "archive_portfolio_prices", (), {})["queue"].name == "interactive"


def test_report_work_uses_default_queue_until_dedicated_worker_is_enabled() -> None:
    schedule = get_beat_schedule()["report-work-dispatch"]
    route = celery_app.amqp.router.route({}, "refresh_report_data", (), {})

    assert schedule["schedule"] == 60.0
    assert route["queue"].name == "default"


def test_smart_market_refresh_runs_afternoon_and_evening() -> None:
    schedule = get_beat_schedule()

    afternoon = schedule["smart-market-refresh-afternoon"]
    evening = schedule["smart-market-refresh-evening"]

    assert afternoon["task"] == "smart_refresh_market_data"
    assert afternoon["schedule"]._orig_hour == 16
    assert afternoon["schedule"]._orig_minute == 0
    assert afternoon["schedule"]._orig_day_of_week == "1-5"
    assert afternoon["args"][1]["scheduled_window"] == "afternoon"
    assert afternoon["args"][1]["mode"] == "scheduled"
    assert afternoon["args"][1]["source"] == "scheduler"
    assert afternoon["args"][1]["include_sec13f"] is True
    assert afternoon["args"][1]["sec13f_universe"] == "us_common_stocks"
    assert afternoon["args"][1]["limit_universe"] == 10000
    assert afternoon["args"][1]["sec13f_limit_universe"] == 10000
    assert afternoon["args"][1]["fundamental_limit"] == 10000
    assert afternoon["args"][1]["fundamental_max_refresh_count"] == 250
    assert afternoon["args"][1]["fundamental_freshness_days"] == 14
    assert afternoon["options"]["expires"] == 6 * 60 * 60

    assert evening["task"] == "smart_refresh_market_data"
    assert evening["schedule"]._orig_hour == 22
    assert evening["schedule"]._orig_minute == 30
    assert evening["schedule"]._orig_day_of_week == "1-5"
    assert evening["args"][1]["scheduled_window"] == "evening"
    assert evening["args"][1]["mode"] == "scheduled"
    assert evening["args"][1]["source"] == "scheduler"
    assert evening["args"][1]["include_sec13f"] is True
    assert evening["args"][1]["limit_universe"] == 10000
    assert evening["args"][1]["fundamental_limit"] == 10000
    assert evening["args"][1]["fundamental_max_refresh_count"] == 250
    assert evening["options"]["expires"] == 6 * 60 * 60

    earnings_afternoon = schedule["earnings-calendar-before-afternoon-refresh"]
    earnings_evening = schedule["earnings-calendar-before-evening-refresh"]
    assert earnings_afternoon["task"] == "refresh_earnings_calendar"
    assert earnings_afternoon["schedule"]._orig_hour == 15
    assert earnings_afternoon["schedule"]._orig_minute == 50
    assert earnings_evening["schedule"]._orig_hour == 22
    assert earnings_evening["schedule"]._orig_minute == 20

    afternoon_repair = schedule["smart-market-refresh-afternoon-repair"]
    evening_repair = schedule["smart-market-refresh-evening-repair"]
    assert afternoon_repair["args"][1]["mode"] == "repair"
    assert afternoon_repair["schedule"]._orig_hour == 18
    assert afternoon_repair["schedule"]._orig_minute == 45
    assert evening_repair["args"][1]["mode"] == "repair"
    assert evening_repair["schedule"]._orig_hour == 1
    assert evening_repair["schedule"]._orig_day_of_week == "2-6"


def test_sec13f_daily_archive_and_recurring_dispatch() -> None:
    schedule = get_beat_schedule()

    backup = schedule["refresh-sec13f-archives-daily"]
    assert backup["task"] == "refresh_sec13f"
    assert backup["args"] == (None, {"archive_only": True, "source": "scheduler"})
    assert backup["schedule"].hour == {3} and backup["schedule"].minute == {30}
    assert backup["options"] == {"expires": 3600, "queue": "reports"}
    dispatch = schedule["sec13f-work-dispatch"]
    assert dispatch["task"] == "refresh_sec13f_due"
    assert dispatch["schedule"] == 300 and dispatch["options"]["expires"] == 240


@pytest.mark.parametrize("day", [2, 3])  # Friday's recheck must run on Saturday too.
def test_index_volume_recheck_runs_after_close_even_when_prices_are_fresh(day: int) -> None:
    job = get_beat_schedule()["market-index-volume-recheck"]
    schedule = job["schedule"]
    schedule.nowfun = lambda: datetime(2026, 10, day, 1, 5, tzinfo=ZoneInfo("Europe/Berlin"))
    assert schedule.is_due(datetime(2026, 10, day, 0, 0, tzinfo=ZoneInfo("Europe/Berlin"))).is_due
    # Use refresh_prices directly so the freshness gate in Smart Repair cannot skip it.
    assert job["task"] == "refresh_prices"
    payload = job["args"][1]
    assert set(payload["tickers"]) == {"^GSPC", "^IXIC", "^DJI", "^RUT", "SPY", "QQQ", "DIA", "IWM"}
    assert payload["include_market_helpers"] is False
    assert payload["incremental"] is True
    assert payload["price_overlap_days"] >= 3


def test_position_atr_monitor_runs_every_minute_on_dedicated_queue() -> None:
    schedule = get_beat_schedule()

    monitor = schedule["position-atr-monitor"]

    assert monitor["task"] == "position_atr_monitor"
    assert monitor["schedule"]._orig_minute == "*"
    assert monitor["schedule"]._orig_hour == "8-23"
    assert monitor["schedule"]._orig_day_of_week == "1-5"
    assert monitor["args"][1]["source"] == "scheduler"
    assert monitor["options"]["expires"] == 50
    assert monitor["options"]["queue"] == "monitor"

    after_hours = schedule["position-atr-monitor-us-after-hours"]
    assert after_hours["task"] == "position_atr_monitor"
    assert after_hours["schedule"]._orig_minute == "*"
    assert after_hours["schedule"]._orig_hour == "0-1"
    assert after_hours["schedule"]._orig_day_of_week == "2-6"
    assert after_hours["options"]["queue"] == "monitor"


def test_disabled_data_jobs_stop_before_work_and_leave_personal_schedules_alone(monkeypatch):
    from app.repositories import settings
    from app.workers.data_jobs import paused_data_job
    celery_app.loader.import_default_modules()
    independent = {"position_atr_monitor", "flush_position_notifications", "check_workspace_alerts",
                   "archive_portfolio_prices", "reconcile_jobs"}
    monkeypatch.setattr(settings, "read_settings", lambda: {"data_jobs_enabled": False})
    for entry in get_beat_schedule().values():
        task = celery_app.tasks[entry["task"]]
        if task.name in independent:
            continue
        result = task.run(*entry.get("args", ()))
        assert result["skipped"] and result["reason"] == "data_jobs_disabled", task.name
    assert paused_data_job("manual-id", {"source": "dashboard"}) is None
    monkeypatch.setattr(settings, "read_settings", lambda: {"data_jobs_enabled": True})
    assert paused_data_job(None, {"source": "scheduler"}) is None
