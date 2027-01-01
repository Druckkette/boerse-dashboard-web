"""Regression cases for geometry, first observation and breakout deadlines."""

from dataclasses import replace
from datetime import timedelta

import numpy as np
import pytest

from app.domain.chart_patterns import PatternParameters, detect_patterns
from tests.domain.test_chart_patterns import fixture, series


@pytest.mark.parametrize(("noise", "bottom", "seed"), [(3, 20, 9), (4, 32, 8), (5, 39, 6)])
def test_scattered_floor_visits_in_noisy_v_are_not_a_cup(noise, bottom, seed):
    v = np.interp(np.arange(1, 66), [0, bottom, 65], [100, 65, 100])
    v += np.random.default_rng(seed).normal(0, noise, len(v))
    bars = series([*np.linspace(60, 100, 60), *v])
    assert not any(p.kind.startswith("cup") for p in detect_patterns("TEST", bars))


def test_box_depth_and_filter_use_the_drawn_ceiling():
    bars = fixture("box")
    for index in (69, 79):
        bars[index] = replace(bars[index], high=101.5)
    box = next(p for p in detect_patterns("X", bars) if p.kind == "box")
    assert box.pivot == 101.5
    assert box.depth_pct == round((1 - box.points[2].value / box.pivot) * 100, 2)
    assert box.depth_pct > 6
    filtered = detect_patterns("X", bars, PatternParameters(box_max_depth_pct=6))
    assert not any(p.kind == "box" and p.start_date == box.start_date for p in filtered)


def test_later_flag_volume_cannot_replace_first_observable_mast():
    bars = fixture("high_tight_flag")
    bars[39] = replace(bars[39], volume=1)
    for i in range(80, 96):
        bars[i] = replace(bars[i], volume=1040)
    params = PatternParameters(require_volume=True)
    first = next(p for p in detect_patterns("X", bars[:96], params) if p.kind == "high_tight_flag")
    assert first.points[0].date == str(bars[40].date)
    later = next(p for p in detect_patterns("X", bars, params) if p.kind == first.kind)
    assert later.id == first.id
    assert later.points == first.points
    assert later.volume_ratio == first.volume_ratio


@pytest.mark.parametrize(("days", "status"), [(35, "breakout"), (36, "expired")])
def test_first_close_above_pivot_must_be_within_deadline(days, status):
    bars = fixture("cup_without_handle")
    cup = next(p for p in detect_patterns("X", bars) if p.kind == "cup_without_handle")
    detected = bars[-2].date
    assert str(detected) == cup.detected_on
    for i in range(2, days + 1):
        day = detected + timedelta(days=i)
        if day.weekday() < 5:
            price = 101 if i == days else 99
            bars.append(replace(bars[-1], date=day, open=price, high=price + 0.1,
                                low=price - 0.1, close=price, volume=2000))
    same = next(p for p in detect_patterns("X", bars) if p.id == cup.id)
    assert same.status == status
    assert same.breakout_on == (str(bars[-1].date) if days == 35 else None)


def test_noisy_rounded_cup_with_broad_floor_survives():
    x = np.linspace(-1, 1, 66)[1:]
    prices = 65 + 35 * x**2 + np.random.default_rng(42).normal(0, 4, len(x))
    prices[-1] = 100
    bars = series([*np.linspace(60, 100, 60), *prices])
    assert any(p.kind == "cup_without_handle" for p in detect_patterns("TEST", bars))
