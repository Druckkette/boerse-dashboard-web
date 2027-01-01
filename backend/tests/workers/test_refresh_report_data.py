from contextlib import nullcontext
from types import SimpleNamespace

from app.workers.tasks import refresh_report_data as report_task


def test_due_assessments_are_screened_together_and_failures_are_retried(monkeypatch):
    first = {"key": "assessment:A", "ticker": "A", "data_group": "assessment", "attempts": 1, "priority": 20}
    second = {"key": "assessment:B", "ticker": "B", "data_group": "assessment", "attempts": 1, "priority": 20}
    third = {"key": "assessment:C", "ticker": "C", "data_group": "assessment", "attempts": 1, "priority": 20}
    claimed = iter([first, None])
    calls = []
    finished = []

    monkeypatch.setattr(report_task.refresh_work, "claim", lambda **kwargs: next(claimed))
    monkeypatch.setattr(report_task.refresh_work, "claim_more", lambda *args, **kwargs: [second, third])
    monkeypatch.setattr(report_task.refresh_work, "finish", lambda item, **kwargs: finished.append((item["ticker"], kwargs)))
    monkeypatch.setattr(report_task.jobs, "create_job", lambda *args, **kwargs: SimpleNamespace(job_id="report-job"))
    monkeypatch.setattr(report_task.jobs, "mark_running", lambda *args, **kwargs: None)
    monkeypatch.setattr(report_task.jobs, "update_progress", lambda *args, **kwargs: None)
    monkeypatch.setattr(report_task.jobs, "mark_done", lambda *args, **kwargs: None)

    from app.services import stock_screening

    def screen(*, source_job_id, only_tickers):
        calls.append((source_job_id, only_tickers))
        return {"missing_tickers": ["B"], "errors": [{"ticker": "C", "error": "No data"}]}

    monkeypatch.setattr(stock_screening, "screen_universe", screen)

    result = report_task._run_package()

    assert calls == [("report-job", ["A", "B", "C"])]
    assert result["processed"] == 3
    assert result["completed"] == 1
    assert result["failed"] == 1
    assert result["waiting_source"] == 1
    assert [(ticker, details["status"]) for ticker, details in finished] == [
        ("A", "current"), ("B", "waiting_source"), ("C", "error")
    ]
    assert finished[1][1]["delay"] == report_task.source_retry_delay(second)
    assert finished[2][1]["error"] == "No data"


def test_missing_source_retries_do_not_churn_low_priority_universe_items():
    assert report_task.source_retry_delay({"attempts": 1, "priority": 20}) == report_task.retry_delay(1)
    assert report_task.source_retry_delay({"attempts": 1, "priority": 80}).days == 1
    assert report_task.source_retry_delay({"attempts": 4, "priority": 80}).days == 14


def test_missing_beta_finishes_as_waiting_source(monkeypatch):
    item = {
        "key": "beta:TEST", "ticker": "TEST", "data_group": "beta", "priority": 80,
        "attempts": 1, "payload": {}, "previous_result": {},
    }
    finished = []
    monkeypatch.setattr(report_task, "_ticker_lock", lambda ticker: nullcontext())
    monkeypatch.setattr(
        report_task,
        "refresh_report_group",
        lambda ticker, group, payload: {"complete": False, "changed": False, "reason": "Provider liefert kein Beta."},
    )
    monkeypatch.setattr(report_task.refresh_work, "finish", lambda item, **kwargs: finished.append(kwargs))

    totals = {"failed": 0, "waiting_source": 0, "changed": 0}
    report_task._run_item(item, "report-job", totals)

    assert totals["failed"] == 0
    assert totals["waiting_source"] == 1
    assert finished[0]["status"] == "waiting_source"
    assert finished[0]["delay"].days == 1


def test_beta_backfill_defers_assessment_until_beta_work_is_drained(monkeypatch):
    item = {
        "key": "beta:TEST", "ticker": "TEST", "data_group": "beta", "priority": 80,
        "attempts": 1, "payload": {}, "previous_result": {},
    }
    queued = []
    finished = []
    monkeypatch.setattr(report_task, "_ticker_lock", lambda ticker: nullcontext())
    monkeypatch.setattr(report_task, "refresh_report_group", lambda *args: {"complete": True, "changed": True})
    monkeypatch.setattr(report_task.refresh_work, "enqueue", lambda requests: queued.extend(requests))
    monkeypatch.setattr(report_task.refresh_work, "finish", lambda item, **kwargs: finished.append(kwargs))

    totals = {"completed": 0, "failed": 0, "waiting_source": 0, "changed": 0}
    report_task._run_item(item, "report-job", totals)

    assert queued[0].data_group == "assessment"
    assert queued[0].priority == 90
    assert totals["completed"] == 1
    assert finished[0]["status"] == "current"


def test_successful_statement_checks_run_before_freshness_expires(monkeypatch):
    item = {'key': 'statements:CLS', 'ticker': 'CLS', 'data_group': 'statements',
            'priority': 10, 'attempts': 1, 'payload': {}, 'previous_result': {}}
    finished = []
    monkeypatch.setattr(report_task, '_ticker_lock', lambda ticker: nullcontext())
    monkeypatch.setattr(report_task, 'refresh_report_group', lambda *args: {'complete': True, 'changed': False})
    monkeypatch.setattr(report_task.refresh_work, 'finish', lambda item, **kwargs: finished.append(kwargs))
    report_task._run_item(item, 'report-job', {'completed': 0, 'failed': 0, 'waiting_source': 0, 'changed': 0})
    assert finished[0]['delay'].days == 13


def test_sec13f_dispatch_claims_only_due_sec_work_without_hour_restriction(monkeypatch):
    from app.workers.scheduler import get_beat_schedule
    claims = []
    queued = []
    monkeypatch.setattr(report_task.refresh_work, "enqueue", lambda items: queued.extend(items))
    monkeypatch.setattr(report_task.refresh_work, "claim", lambda **kwargs: claims.append(kwargs))
    result = report_task.refresh_sec13f_due()
    assert queued[0].data_group == "sec13f"
    assert claims == [{"allow_sec": True, "data_group": "sec13f"}]
    assert result["processed"] == 0
    assert get_beat_schedule()["sec13f-work-dispatch"]["schedule"] == 300.0


def test_sec13f_success_uses_current_cadence(monkeypatch):
    from datetime import timedelta
    from app.services import sec13f
    finished = []
    monkeypatch.setattr(sec13f, "refresh_institutional_13f_from_sec", lambda *a: {"ok": True, "records_written": 0})
    monkeypatch.setattr(report_task, "refresh_interval", lambda: timedelta(hours=1))
    monkeypatch.setattr(report_task.refresh_work, "finish", lambda item, **kwargs: finished.append(kwargs))
    report_task._run_item({"data_group": "sec13f", "attempts": 1}, "report-job",
                          {"completed": 0, "failed": 0, "waiting_source": 0})
    assert finished[0]["status"] == "current"
    assert finished[0]["delay"] == timedelta(hours=1)


def test_sec13f_error_does_not_inherit_week_long_statement_backoff(monkeypatch):
    from datetime import timedelta
    from app.services import sec13f
    finished = []
    def fail(*args):
        raise ValueError("Bad source record")
    monkeypatch.setattr(sec13f, "refresh_institutional_13f_from_sec", fail)
    monkeypatch.setattr(report_task, "refresh_interval", lambda: timedelta(hours=1))
    monkeypatch.setattr(report_task.refresh_work, "finish", lambda item, **kwargs: finished.append(kwargs))
    report_task._run_item({"data_group": "sec13f", "attempts": 30}, "report-job",
                          {"completed": 0, "failed": 0, "waiting_source": 0})
    assert finished[0]["status"] == "error"
    assert finished[0]["delay"] == timedelta(hours=1)
