import pytest
import pandas as pd
from app.services.portfolio import _align_price_series_to_calendar

@pytest.mark.parametrize("source,days,expected",[
 ("2026-12-30",["2026-12-30"],[True]),
 ("2026-12-30",["2026-12-30","2026-12-31","2027-01-01","2027-01-04"],[True,True,True,False]),
 ("2026-01-11",["2026-01-09","2026-01-12"],[False,False]),
 ("2026-12-29",["2026-12-29","2026-12-30","2026-12-31"],[True,False,False])])
def test_non_session_year_boundary(source,days,expected):
    result=_align_price_series_to_calendar(pd.Series([44.],index=pd.to_datetime([source])),pd.to_datetime(days),exchange='XETR')
    assert result.notna().tolist()==expected
