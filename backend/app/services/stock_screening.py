from __future__ import annotations

import hashlib
import json
import csv
import logging
import zlib
from app.members import context as members
from io import StringIO
from dataclasses import asdict, is_dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from time import monotonic

from app.domain.stocks import assessment
from app.repositories import jobs, stock_assessments, universes, portfolio
from app.services.workspace import get_workspace_state
from app.repositories.stock_assessments import StockAssessmentSnapshotWrite
from app.services.market_calendar import expected_us_market_session
from app.services.stocks import _assessment_score_weights, _load_assessment_inputs, _to_ranking_item
from app.schemas import StockScreeningFilters
from app.services.assessment_quality import dependency_quality
from app.services.assessment_version import calculation_identity, criterion_id
from app.workers.tasks.common import raise_if_cancelled


BATCH_SIZE = 40
logger = logging.getLogger(__name__)


def _json_default(value):
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError(f"Unsupported screening input: {type(value).__name__}")


def input_fingerprint(inputs: dict, *, engine_version: str, today: date) -> str:
    # Earnings proximity changes with the calendar even when source data does not.
    encoded = json.dumps([engine_version, today, inputs], default=_json_default, sort_keys=True)
    return hashlib.sha256(encoded.encode()).hexdigest()


class SnapshotBatch:
    """Hold only compressed JSON across batches until the atomic publication."""
    def __init__(self):
        self.rows = []
        self.tickers = []
        self.criteria = set()
        self.stale = 0
        self.latest = None
        self.summary = {}

    def append(self, row):
        data = row.item_json
        self.criteria.update(check["label"] for check in data["checks"])
        self.stale += int(data["prices_stale"])
        self.latest = max(self.latest or row.as_of, row.as_of)
        self.tickers.append(row.ticker)
        self.rows.append((row.ticker, row.name, row.as_of, row.overall_score, row.technical_score,
                          zlib.compress(json.dumps(data, default=_json_default).encode(), 1)))

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return [self[i] for i in range(*index.indices(len(self)))]
        *fields, packed = self.rows[index]
        data = json.loads(zlib.decompress(packed))
        data["_screening"] = self.summary
        return StockAssessmentSnapshotWrite(*fields, data)


def screen_universe(*, source_job_id: str = "", only_tickers: list[str] | None = None) -> dict:
    market_revision = None
    if members.enabled:
        from app.members.tasks import ranking_revision, sync_instruments
        with members.connect() as db:
            market_revision = ranking_revision(db)
            sync_instruments(db)
    tickers = list(dict.fromkeys(only_tickers if only_tickers is not None else universes.list_universe_tickers(limit=None)))
    if only_tickers is None:
        tickers = list(dict.fromkeys([*tickers, *get_workspace_state().watchlist, *(row.ticker for row in portfolio.list_open_positions())]))
    if not tickers:
        raise ValueError("Das Aktienuniversum ist leer. Bitte zuerst das Aktienuniversum laden.")
    try:
        revisions = stock_assessments.input_revisions(tickers) if only_tickers is not None else stock_assessments.input_revisions()
    except stock_assessments.StockAssessmentRepositoryUnavailable:
        revisions = {}  # Legacy schema: retain full, safe input comparison.
    started = monotonic()
    today = date.today()
    expected_date = expected_us_market_session().date.isoformat()
    engine_version = hashlib.sha256(
        Path(assessment.__file__).read_bytes()
        + Path(__file__).read_bytes()
        + Path(__file__).with_name("stocks.py").read_bytes()
        + Path(__file__).with_name("assessment_quality.py").read_bytes()
        + f"{expected_date}:{expected_us_market_session().phase}".encode()
    ).hexdigest()
    writes = SnapshotBatch()
    missing = []
    errors = []
    reused = 0
    calculated = 0
    current_job = jobs.get_job(source_job_id) if source_job_id else None
    base_progress = min(90, max(5, current_job.progress)) if current_job else 5
    score_weights = _assessment_score_weights()

    for offset in range(0, len(tickers), BATCH_SIZE):
        if source_job_id:
            raise_if_cancelled(source_job_id)
            jobs.update_progress(
                source_job_id,
                progress=min(95, base_progress + int((95 - base_progress) * offset / len(tickers))),
                step=f"Aktien bewerten {offset}/{len(tickers)}",
                message=f"{calculated} neu berechnet, {reused} unverändert, {len(missing)} ohne ausreichende Kurse.",
            )
        # Read each dependency once per bounded batch. Database failures abort publication.
        batch = tickers[offset:offset + BATCH_SIZE]
        # Fetch only this batch. The last published universe can contain hundreds
        # of MB of nested diagnostics and must not coexist with all new rows.
        cached = {row.ticker: row for row in stock_assessments.list_all_snapshots(batch)}
        revision_keys = {
            ticker: input_fingerprint(
                {"revision": revisions[ticker], "score_weights": score_weights},
                engine_version=engine_version,
                today=today,
            )
            for ticker in batch if ticker in revisions
        }
        unchanged = {
            ticker for ticker in batch if ticker in cached and ticker in revision_keys
            and cached[ticker].item_json.get("_dependency_revision") == revision_keys[ticker]
        }
        for ticker in unchanged:
            item = dict(cached[ticker].item_json)
            item["prices_stale"] = item["as_of"] < expected_date
            writes.append(StockAssessmentSnapshotWrite(
                ticker=ticker, name=item["name"], as_of=date.fromisoformat(item["as_of"]),
                overall_score=item["overall_score"], technical_score=item["technical_score"], item_json=item,
            ))
            reused += 1
        changed = [ticker for ticker in batch if ticker not in unchanged]
        inputs_batch = _load_assessment_inputs(changed, strict=True) if changed else []
        for ticker, rs_row, inputs in inputs_batch:
            # One immutable configuration for the whole run, even during a settings edit.
            if "score_weights" in inputs:
                inputs["score_weights"] = score_weights
            fingerprint = input_fingerprint(inputs, engine_version=engine_version, today=today)
            previous = cached.get(ticker)
            if previous and previous.item_json.get("_input_fingerprint") == fingerprint:
                item = dict(previous.item_json)
                reused += 1
            else:
                try:
                    result = assessment.compute_stock_assessment(ticker, **inputs)
                    calculated += 1
                    if result.source != "database":
                        missing.append(ticker)
                        continue
                    item = _to_ranking_item(result, rs_row.name if rs_row else ticker).model_dump(mode="json")
                    item["checks"] = [{**asdict(check), "id": criterion_id(check.label)} for check in result.checks]
                    item["fundamentals_available"] = result.fundamentals_available
                    item["rs_line_available"] = inputs["rs_context"].get("ema21") is not None
                    item["institutional_available"] = bool(inputs["institutional_context"])
                    item["volume_ratio_50d"] = result.metrics.volume_ratio_50d
                    item["next_earnings_date"] = result.earnings.next_earnings_date if result.earnings else None
                    item["positive_signals"] = [signal.label for signal in result.chart_signals if signal.category == "positive"]
                    item["negative_signals"] = [signal.label for signal in result.chart_signals if signal.category == "negative"]
                    item["signals"] = [asdict(signal) for signal in result.chart_signals if signal.display_relevant]
                    item["overall_v2"] = dict(result.overall_v2)
                    item["technical_v2"] = dict(result.technical_v2)
                    item["fundamental_v2"] = dict(result.fundamental_v2)
                    item["chart_v2"] = dict(result.chart_v2)
                    item["moving_average_v2"] = dict(result.moving_average_v2)
                    item["setup"] = dict(result.setup)
                    item["eligibility"] = dict(result.eligibility)
                    item["_input_fingerprint"] = fingerprint
                except (ValueError, TypeError, ArithmeticError) as exc:
                    errors.append({"ticker": ticker, "error": f"{type(exc).__name__}: {exc}"[:200]})
                    continue
            item["calculation"] = calculation_identity(score_weights)
            item["prices_stale"] = item["as_of"] < expected_date
            if ticker in revision_keys:
                item["_dependency_revision"] = revision_keys[ticker]
            item["data_quality"] = dependency_quality(inputs["fundamentals_context"], inputs["institutional_context"], inputs["rs_context"])
            item["dependencies_current"] = all(value["status"] == "fresh" for value in item["data_quality"].values())
            writes.append(StockAssessmentSnapshotWrite(
                ticker=ticker, name=item["name"], as_of=date.fromisoformat(item["as_of"]),
                overall_score=item["overall_score"], technical_score=item["technical_score"], item_json=item,
            ))

    if not writes and only_tickers is None:
        raise ValueError("Keine Aktie bewertbar. Bestehende Bestenliste bleibt erhalten; bitte Kursdaten prüfen.")
    summary = {
        "ok": bool(writes) or not errors, "universe_count": len(tickers), "records_seen": len(tickers),
        "records_written": len(writes), "reused_count": reused, "calculated_count": calculated,
        "missing_count": len(missing), "missing_tickers": missing, "error_count": len(errors),
        "errors": errors[:50], "partial": bool(missing or errors),
        "stale_count": writes.stale,
        "generated_at": datetime.now(UTC).isoformat(), "duration_seconds": round(monotonic() - started, 2),
        "source_job_id": source_job_id, "as_of": writes.latest.isoformat() if writes else None,
    }
    if not writes:
        return summary
    # Compact run statistics accompany every row so publication is one atomic transaction.
    run_summary = {key: value for key, value in summary.items() if key not in {"errors", "missing_tickers"}}
    run_summary["criteria"] = sorted(writes.criteria)
    if market_revision:
        run_summary["market_revision"] = market_revision
    writes.summary = run_summary
    if source_job_id:
        raise_if_cancelled(source_job_id)
    stock_assessments.replace_snapshots(writes, source_job_id=source_job_id, **({"replace_all": False} if only_tickers is not None else {}))
    if only_tickers is None:
        # Re-read the committed revision for daily rankings. Drop the working
        # set before that read, including the last batch of long histories.
        del writes, cached, inputs_batch
        # A compact read of prepared scores and recent bars; no second assessment pass.
        from app.services.daily_opportunities import refresh_top_daily
        try:
            summary["top_daily"] = refresh_top_daily(job_id=source_job_id)
        except Exception as exc:
            # The market and assessment publication must remain usable even if
            # this optional shortlist cannot be generated yet.
            logger.exception("Daily stock shortlist refresh failed")
            summary["top_daily"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:200]}
            summary["partial"] = True
    return summary


def get_screening(filters: StockScreeningFilters, *, export: bool = False) -> dict:
    result = stock_assessments.query_screening(filters, expected_date=expected_us_market_session().date, export=export)
    identity = calculation_identity(_assessment_score_weights())
    result["summary"].pop("market_revision", None)
    result["summary"]["calculation"] = identity
    result["criterion_options"] = [{"id": criterion_id(label), "label": label} for label in result["criteria"]]
    for row in result["rows"]:
        row["configuration_current"] = (row.get("calculation") or {}).get("configuration_hash") == identity["configuration_hash"]
    return result


def screening_csv(filters: StockScreeningFilters) -> str:
    result = get_screening(filters, export=True)
    labels = result["criteria"]
    output = StringIO()
    output.write("\ufeff")
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["Platz", "Ticker", "Name", "Gesamtscore", "Technisch", "Fundamental", "Trend", "Chart", "RS", "Warnungen", "Kursstand", "Kurse veraltet", "Fundamentals vorhanden", "RS-Linie vorhanden", "13F vorhanden", *labels])
    for index, row in enumerate(result["rows"], 1):
        checks = {item["label"]: item for item in row.get("checks", [])}
        values = [index, row["ticker"], row["name"], row["overall_score"], row["technical_score"],
                  row["fundamental_score"] if row.get("fundamentals_available") else "",
                  row["moving_average_score"], row["chart_behavior_score"], row.get("rs_rating"),
                  row["warnings_count"], row["as_of"], row["prices_stale"], row.get("fundamentals_available"),
                  row.get("rs_line_available"), row.get("institutional_available")]
        for label in labels:
            check = checks.get(label)
            values.append(("Erfüllt: " if check["passed"] else "Nicht erfüllt: ") + check["detail"] if check else "Nicht verfügbar")
        writer.writerow([_csv_cell(value) for value in values])
    return output.getvalue()


def _csv_cell(value) -> str:
    text = str(value) if value is not None else ""
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r", "\n")) else text
