"""Fred RS scoring; Apache-2.0. See NOTICE and LICENSE beside this file.

The three functions below are copied verbatim from rs_ranking.py at
848d15839cfe6314ea78939331d4a438167f5e84. Only the import/module wrapper
and the percentile adapter are dashboard additions.
"""
import pandas as pd

SOURCE_REVISION = "848d15839cfe6314ea78939331d4a438167f5e84"

def relative_strength(closes: pd.Series, closes_ref: pd.Series):
    rs_stock = strength(closes)
    rs_ref = strength(closes_ref)
    rs = (1 + rs_stock) / (1 + rs_ref) * 100
    rs = int(rs * 100) / 100
    return rs

def strength(closes: pd.Series):
    """Yearly performance, most recent quarter weighted double."""
    try:
        q1 = quarters_perf(closes, 1)
        q2 = quarters_perf(closes, 2)
        q3 = quarters_perf(closes, 3)
        q4 = quarters_perf(closes, 4)
        return 0.4 * q1 + 0.2 * q2 + 0.2 * q3 + 0.2 * q4
    except:
        return 0

def quarters_perf(closes: pd.Series, n):
    length = min(len(closes), n * int(252 / 4))
    prices = closes.tail(length)
    pct_chg = prices.pct_change().dropna()
    perf_cum = (pct_chg + 1).cumprod() - 1
    return perf_cum.tail(1).item()


def percentiles(scores: pd.Series) -> pd.Series:
    """Same qcut operation as Fred; NaNs are not valid ratings."""
    return pd.qcut(scores, 100, labels=False, duplicates="drop")
