from datetime import date, timedelta

from app.services.freshness import _required_13f_period
from app.services.market_calendar import completed_us_market_session, expected_us_market_session, previous_us_market_session_date
from app.domain.stocks.instrument_type import required_histories, inapplicable_reason


def dependency_quality(fundamentals: dict, institutional: dict, rs: dict, *, today: date | None = None) -> dict[str, dict]:
    today = today or date.today()
    required_period = _required_13f_period(today)[0]
    completed_session = completed_us_market_session().date
    rs_date = (
        previous_us_market_session_date(expected_us_market_session().date)
        if rs.get("source") == "csv_latest"
        else completed_session
    )

    def state(value, minimum):
        try:
            return "fresh" if minimum <= date.fromisoformat(str(value)) <= today else "stale"
        except (ValueError, TypeError):
            return "missing"

    histories = (
        ("eps_quarter_history", "eps_current_quarter", "eps_same_quarter_last_year"),
        ("annual_eps_history", "eps_current_year", "eps_previous_year"),
        ("revenue_quarter_history", "revenue_current_quarter", "revenue_same_quarter_last_year"),
        ("annual_revenue_history", "revenue_current_year", "revenue_previous_year"),
    )
    instrument_type = fundamentals.get("instrument_type", "unknown")
    needed = required_histories(instrument_type)
    histories_complete = all(
        isinstance(fundamentals.get(key), list) and len(fundamentals[key]) >= 3
        and all(isinstance(item, dict) and item.get(current) is not None and item.get(previous) is not None for item in fundamentals[key][:3])
        for key, current, previous in histories if key in needed
    )
    report_state = fundamentals.get("report_refresh") or {}
    fundamental_status = state(fundamentals.get("as_of"), today - timedelta(days=14))
    if inapplicable_reason(instrument_type):
        fundamental_status = "fresh"
    if report_state.get("complete") is False and not (
        report_state.get("reason_code") == "provider_rate_limited" and histories_complete
    ):
        fundamental_status = "stale"
    return {
        "fundamentals": {"status": fundamental_status, "as_of": fundamentals.get("as_of"), "label": "Fundamental-Cache", "expected": report_state.get("expected_period")},
        "institutional": {"status": state(institutional.get("report_period"), required_period), "as_of": institutional.get("report_period"), "expected": required_period.isoformat(), "label": "13F-Berichtsperiode"},
        "rs": {"status": "stale" if rs.get("invalid_rating") else state(rs.get("as_of"), rs_date), "as_of": rs.get("as_of"),
               "expected": rs_date.isoformat(), "label": "RS-Rating", "source": rs.get("source")},
        "rs_line": {
            "status": state(rs.get("line_as_of"), completed_session)
            if rs.get("ema21") is not None and rs.get("rs_line_last") is not None else "missing",
            "as_of": rs.get("line_as_of"), "expected": completed_session.isoformat(), "label": "RS-Linie",
        },
        "histories": {"status": "fresh" if histories_complete else "missing", "as_of": fundamentals.get("as_of"),
                      "label": "Fundamentalkriterium für diesen Wertpapiertyp nicht anwendbar" if inapplicable_reason(instrument_type)
                      else "EPS-/Umsatz-Jahreshistorien" if instrument_type == "foreign_private_issuer"
                      else "EPS-/Umsatz-Historien (3 Quartale und 3 Jahre)"},
    }
