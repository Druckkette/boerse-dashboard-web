"""Differential checks against the copied upstream file, not a second approximation."""
import ast
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.vendor.fred_rs import core
from app.data_sources.fred_rs_prices import parse_listed_symbols, eligible_profile


def original_functions():
    source=(Path(__file__).parents[2]/'fixtures/fred_rs/rs_ranking_upstream.py.txt').read_text()
    tree=ast.parse(source)
    functions=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('strength','quarters_perf','relative_strength')]
    namespace={'pd':pd}
    exec(compile(ast.Module(body=functions,type_ignores=[]),'original_fred.py','exec'),namespace)
    return namespace


@pytest.mark.parametrize('length',[120,121,125,126,188,189,251,252,253,380])
def test_original_scoring_functions_match_byte_for_byte_and_numerically(length):
    original=original_functions()
    rng=np.random.default_rng(length)
    stock=pd.Series(100*np.cumprod(1+rng.normal(.001,.04,length)))
    benchmark=pd.Series(100*np.cumprod(1+rng.normal(.0005,.01,380)))
    assert core.relative_strength(stock,benchmark)==original['relative_strength'](stock,benchmark)
    for quarter in (1,2,3,4):
        assert core.quarters_perf(stock,quarter)==original['quarters_perf'](stock,quarter)
    ours=ast.parse(Path(core.__file__).read_text())
    upstream=ast.parse((Path(__file__).parents[2]/'fixtures/fred_rs/rs_ranking_upstream.py.txt').read_text())
    for name in ('strength','quarters_perf','relative_strength'):
        def get(t):
            return next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name==name)
        assert ast.dump(get(ours))==ast.dump(get(upstream))


def test_percentiles_keep_freds_tie_and_bin_rules():
    scores=pd.Series([1]*60+list(np.linspace(2,100,500)))
    pd.testing.assert_series_equal(core.percentiles(scores),pd.qcut(scores,100,labels=False,duplicates='drop'))


def test_fred_nasdaq_universe_does_not_silently_use_our_common_stock_filter():
    listing='Header\nY|SPACU|Unit|Q||N|100|N\nY|BRK-B|Class|N||N|100|N\nY|FUND|ETF|N||Y|100|N\nY|TEST|Test|Q||N|100|Y\nY|AAPL|Stock|Q||N|100|N'
    assert parse_listed_symbols(listing)==['SPACU','AAPL']
    assert eligible_profile({'sector':'Technology','industry':'Unknown'})
    assert not eligible_profile({'sector':'Unknown','industry':'Unknown'})
