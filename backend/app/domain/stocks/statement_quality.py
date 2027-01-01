"""One period policy for imported statements, persisted summaries and backfills."""
from datetime import date
from math import isfinite

GROWTH = {
    "eps_quarter_history": "quarterly_eps_growth_pct",
    "annual_eps_history": "annual_eps_growth_pct",
    "revenue_quarter_history": "quarterly_revenue_growth_pct",
    "annual_revenue_history": "annual_revenue_growth_pct",
}

def series(raw, key):
    values = raw.get(key)
    if values is None:
        return {}
    out = {}
    for stamp, value in values.items():
        try:
            day = date.fromisoformat(str(stamp)[:10])
            number = float(value)
        except (ValueError, TypeError, OverflowError):
            continue
        if isfinite(number):
            out[day] = number
    return out


def quarter_ends(values):
    days = []
    for day in sorted(values, reverse=True):
        if not days or (days[-1] - day).days >= 45:
            days.append(day)
        if len(days) == 4:
            break
    return days


def continuous(days):
    return len(days) == 4 and all(60 <= (a-b).days <= 120 for a,b in zip(days, days[1:]))


def equity_ratio(income, end, equity):
    latest = equity.get(end)
    if latest is None:
        return None, "equity_period", None
    prior = min((d for d in equity if 350 <= (end-d).days <= 380),
                key=lambda d: abs((end-d).days-365), default=None)
    if prior is None:
        return None, "missing_prior_equity", None
    opening = equity[prior]
    avg = (opening + latest) / 2
    if min(opening, latest) <= 0:
        return None, "nonpositive_equity", avg
    return round(income / avg * 100, 1), None, avg


def ratios(raw):
    net = series(raw, "NetIncome")
    rev = series(raw, "TotalRevenue")
    equity = {**series(raw, "AnnualStockholdersEquity"), **series(raw, "StockholdersEquity")}
    days = quarter_ends(net)
    sales_days = quarter_ends(rev)
    flags = {key: max(rows).isoformat() for key,rows in
             (("income_end",net),("revenue_end",rev),("equity_end",equity)) if rows}
    if not continuous(days):
        return None, None, dict(flags, roe="incomplete_income", margin="incomplete_income")
    income = round(sum(net[d] for d in days), 2)
    roe, reason, _ = equity_ratio(income, days[0], equity)
    if reason:
        flags["roe"] = reason
    margin = None
    if days != sales_days:
        flags["margin"] = "revenue_period"
    else:
        sales = round(sum(rev[d] for d in days), 2)
        if sales > 0:
            margin = round(income / sales * 100, 1)
        else:
            flags["margin"] = "nonpositive_revenue"
    return roe, margin, flags


def annual_rows(raw):
    income = series(raw, "AnnualNetIncome")
    equity = {**series(raw, "StockholdersEquity"), **series(raw, "AnnualStockholdersEquity")}
    if not income:
        # Only use complete calendar years, preserve the real last quarter date.
        quarterly = series(raw, "NetIncome")
        for year in {d.year for d in quarterly}:
            days = quarter_ends({d for d in quarterly if d.year == year})
            if continuous(days) and len({(d.month-1)//3 for d in days}) == 4:
                income[days[0]] = sum(quarterly[d] for d in days)
    years = {}
    for day in sorted(income, reverse=True):
        if day.year in years:
            continue
        value, flag, avg = equity_ratio(income[day], day, equity)
        years[day.year] = dict(fiscal_year=str(day.year), roe_pct=value, flag=flag,
                               net_income=income[day], shareholders_equity=avg)
        if len(years) == 5:
            break
    return list(years.values())


def align(values):
    meta = dict(values.get("metadata_json") or {})
    enrich = dict(meta.get("enrichment") or {})
    for key, field in GROWTH.items():
        rows = meta.get(key) or []
        if rows and "growth_pct" in rows[0]:
            values[field] = rows[0]["growth_pct"]
            if "quarter" in key:
                rates = [row.get("growth_pct") if not row.get("flag") else None for row in rows[:3]]
                values[field.replace("growth_pct","accelerating")] = (
                    rates[0] > rates[1] > rates[2] if len(rates)==3 and None not in rates else None)
    raw = enrich.get("raw_series") or {}
    history = meta.get("roe_history") or []
    if raw and any(raw.get(k) for k in ("NetIncome","TotalRevenue","StockholdersEquity","AnnualStockholdersEquity")):
        values["roe_pct"], values["profit_margin_pct"], flags = ratios(raw)
        rows = annual_rows(raw)
        if rows:
            history = rows
        if history and str(history[0].get("fiscal_year","")).isdigit():
            year = int(history[0]["fiscal_year"])
            end = max((d for key in ("AnnualNetIncome","NetIncome") for d in series(raw,key) if d.year==year), default=None)
            if end is None or (date.today()-end).days > 550 or end > date.today():
                flags["annual_roe"] = "stale"
                history = [dict(row, roe_pct=None, flag="stale") for row in history]
        meta["ratio_quality"] = flags
    if history:
        history = [dict(row,roe_pct=None,flag="nonpositive_equity")
                   if row.get("shareholders_equity") is not None and float(row["shareholders_equity"])<=0
                   else row for row in history]
        meta["roe_history"] = history
        if enrich:
            enrich.update(roe_history=history,annual_roe=history)
            meta["enrichment"] = enrich
    values["metadata_json"] = meta
    return values
