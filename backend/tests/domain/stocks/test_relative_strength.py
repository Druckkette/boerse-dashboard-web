from datetime import date, timedelta
import pytest
from app.domain.stocks.relative_strength import ClosePoint, compute_relative_strength_line, compute_relative_strength_ratings
from app.vendor.fred_rs.core import quarters_perf


def _series(growth, days=320):
    return [ClosePoint(date(2025,1,1)+timedelta(days=i),100*(1+growth)**i) for i in range(days)]


def test_fred_ranks_leaders_above_laggards_and_preserves_technical_lines():
    rows=compute_relative_strength_ratings({"SPY":_series(.001),"LEAD":_series(.002),"MATCH":_series(.001),"LAG":_series(.0001)})
    assert [r.ticker for r in rows]==["LEAD","MATCH","LAG"]
    assert [r.rating for r in rows]==[99,49,1]
    assert rows[0].metadata["rs_rating_model"]=="fred_rs_compatible_v3"
    assert rows[0].metadata["rs_ema21_last"] is not None
    assert rows[0].metadata["rs_history"]


def test_rating_requires_benchmark():
    assert not compute_relative_strength_ratings({"STOCK":_series(.001)})


def test_short_ipo_history_follows_fred_120_close_minimum():
    rows=compute_relative_strength_ratings({"SPY":_series(.001),"IPO":_series(.003,120),"SHORT":_series(.004,119),"OLD":_series(.002)})
    assert {r.ticker for r in rows}=={"IPO","OLD"}


def test_freds_252_closes_mean_251_return_intervals():
    s=__import__("pandas").Series(range(1,254),dtype=float)
    assert quarters_perf(s,4)==pytest.approx(253/2-1)


def test_benchmark_normalizes_score_without_changing_percentile_order():
    stocks={"LEAD":_series(.003),"LAG":_series(.0001)}
    flat=compute_relative_strength_ratings({**stocks,"SPY":_series(0)})
    rising=compute_relative_strength_ratings({**stocks,"SPY":_series(.005)})
    assert [(r.ticker,r.rating) for r in flat]==[(r.ticker,r.rating) for r in rising]
    assert flat[0].score!=rising[0].score


def test_freds_590_score_filter_is_not_replaced_by_a_different_quality_filter():
    base=_series(0)
    winner=[ClosePoint(p.date,p.close if i<290 else p.close*8) for i,p in enumerate(base)]
    rows=compute_relative_strength_ratings({"SPY":base,"CAP":winner,"NORMAL":_series(.001),"OTHER":_series(.002)})
    assert {r.ticker for r in rows}=={"NORMAL","OTHER"}


def test_former_quarter_average_false_leader_is_weak_with_freds_original_score():
    prices=[100.0]
    for change in (14.0,-.60625,-.80423,-.8629):
        start=prices[-1]
        prices.extend(start*(1+change)**(i/63) for i in range(1,64))
    points=[ClosePoint(p.date,price) for p,price in zip(_series(0,253),prices)]
    rows=compute_relative_strength_ratings({"SPY":_series(0,253),"BURU_LIKE":points,"FLAT":_series(0,253),"UP":_series(.002,253)})
    assert next(r for r in rows if r.ticker=="BURU_LIKE").rating==1


def test_technical_cache_does_not_change_fred_rating_or_reapply_cash_adjustments():
    adjusted={"SPY":_series(.001),"A":_series(.002),"B":_series(.0001)}
    a=compute_relative_strength_ratings(adjusted)
    b=compute_relative_strength_ratings(adjusted,technical_series={"SPY":_series(.001),"A":_series(.004),"B":_series(.003)})
    assert [(r.ticker,r.rating,r.score) for r in a]==[(r.ticker,r.rating,r.score) for r in b]
    assert a[0].metadata["rs_line_last"]!=b[0].metadata["rs_line_last"]


def test_single_stock_rs_line_remains_independent_of_universe_rating():
    result=compute_relative_strength_line(_series(.002),_series(.001))
    assert result.metadata["above_21"] and result.metadata["above_50"]
    assert len(result.metadata["rs_history"])==320


def test_single_stock_line_still_rejects_unverified_mixed_reverse_split():
    stock=_series(.001)
    mixed=[ClosePoint(p.date,p.close/80 if i<280 else p.close) for i,p in enumerate(stock)]
    assert compute_relative_strength_line(mixed,stock) is None
    assert compute_relative_strength_line(mixed,stock,verified_stock_jumps={mixed[280].date.isoformat()}) is not None
