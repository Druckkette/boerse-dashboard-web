from datetime import date
from app.repositories import portfolio_price_archive as store
from app.members.tasks import archive_due

def test_bounded_batches(monkeypatch):
    sizes=[]
    def batch(symbols):
        sizes.append(len(symbols))
        return 2*len(symbols)
    monkeypatch.setattr(store,'_archive_batch',batch)
    assert store.archive_cached_inputs({f"X{i}" for i in range(21)}|{"x0"," "})==42
    assert sizes==[8,8,5]
    assert store.archive_cached_inputs(set())==0


def test_same_session_skips_only_if_record_is_present():
    class Connection:
        row=None
        def execute(self,stmt,params):
            if stmt.startswith('SELECT'):
                assert params==('2026-12-29',)
            return self
        def fetchone(self):
            return self.row
    db=Connection()
    assert archive_due(db, date(2026,12,29))
    db.row=(1,)
    assert not archive_due(db, date(2026,12,29))


def test_member_schedule_catches_up_after_sleep_and_bounds_retries():
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    from app.members.tasks import next_sync
    from app.workers.archive_schedule import latest_window
    fri = datetime(2026, 12, 18, 22, 40, tzinfo=ZoneInfo("Europe/Berlin"))
    assert latest_window(fri) == fri
    assert latest_window(fri - timedelta(seconds=1)) == fri.replace(hour=6, minute=15)
    first = next_sync(None, fri)
    assert first and next_sync(first, fri + timedelta(minutes=14)) is None
    second = next_sync(first, fri + timedelta(minutes=15))
    third = next_sync(second, fri + timedelta(minutes=30))
    assert next_sync(third, fri + timedelta(hours=1)) is None
    sunday = fri + timedelta(days=2)
    assert next_sync(third, sunday)[0] == (fri + timedelta(days=1)).replace(hour=6, minute=15)
