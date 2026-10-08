from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collectors"))
from drawdown_fields import DRAWDOWN_COLUMNS, drawdown_fields


def fixture(closes=None, periods=127):
    dates = pd.bdate_range("2026-01-01", periods=periods)
    values = np.arange(100., 100. + periods) if closes is None else np.array(closes, dtype=float)
    return pd.DataFrame({"Adj Close": values, "Close": values * 2}, index=dates), dates


def calculate(frame, dates, **kwargs):
    return drawdown_fields(frame, dates[-1], dates, **kwargs)


def test_rising_prices_are_true_zero_for_all_windows():
    frame, dates = fixture()
    assert calculate(frame, dates) == dict.fromkeys(DRAWDOWN_COLUMNS, 0.)


def test_drop_and_recovery_uses_prior_peak_not_final_distance_from_high():
    frame, dates = fixture([100.] * 124 + [120., 60., 130.])
    assert list(calculate(frame, dates).values()) == pytest.approx([-50.] * 3)


def test_chronological_peak_must_precede_trough():
    frame, dates = fixture([200.] * 106 + [50.] + [100.] * 20)
    result = calculate(frame, dates)
    assert result[DRAWDOWN_COLUMNS[0]] == 0.
    assert result[DRAWDOWN_COLUMNS[1]] == -75.


def test_anchor_is_required_and_included_in_twenty_transitions():
    frame, dates = fixture([200.] + [100.] * 20, periods=21)
    assert calculate(frame, dates)[DRAWDOWN_COLUMNS[0]] == -50.
    assert all(pd.isna(v) for v in calculate(frame.iloc[1:], dates).values())


@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf, 0., -1., "bad"])
def test_invalid_adjusted_close_remains_missing_without_raw_close_fallback(bad):
    frame, dates = fixture()
    frame["Adj Close"] = frame["Adj Close"].astype(object)
    frame.iloc[-2, frame.columns.get_loc("Adj Close")] = bad
    assert all(pd.isna(v) for v in calculate(frame, dates).values())


def test_missing_calendar_session_does_not_extend_lookback():
    frame, dates = fixture()
    assert all(pd.isna(v) for v in calculate(frame.drop(dates[-5]), dates).values())


def test_bad_old_row_only_invalidates_windows_containing_it():
    frame, dates = fixture()
    frame.loc[dates[0], "Adj Close"] = np.nan
    result = calculate(frame, dates)
    assert result[DRAWDOWN_COLUMNS[0]] == result[DRAWDOWN_COLUMNS[1]] == 0.
    assert pd.isna(result[DRAWDOWN_COLUMNS[2]])


def test_input_order_and_identical_duplicate_dates_are_safe():
    frame, dates = fixture()
    duplicate = pd.concat([frame, frame.iloc[[-2]]]).iloc[::-1]
    assert calculate(duplicate, dates) == calculate(frame, dates)


def test_conflicting_duplicate_dates_cannot_select_latest_or_first():
    frame, dates = fixture()
    bad = frame.iloc[[-2]].copy()
    bad["Adj Close"] = 1.
    assert all(pd.isna(v) for v in calculate(pd.concat([frame, bad]), dates).values())


def test_future_rows_are_ignored_and_missing_endpoint_is_not_stale_output():
    frame, dates = fixture()
    future = pd.DataFrame({"Adj Close": [1.], "Close": [1.]}, index=[dates[-1] + pd.Timedelta(days=3)])
    assert calculate(pd.concat([frame, future]), dates) == calculate(frame, dates)
    assert all(pd.isna(v) for v in calculate(frame.iloc[:-1], dates).values())


def test_close_only_requires_explicit_adjustment_provenance():
    frame, dates = fixture()
    frame = frame.drop(columns="Adj Close")
    assert all(pd.isna(v) for v in calculate(frame, dates).values())
    assert list(calculate(frame, dates, adjusted_close=True).values()) == [0.] * 3


def test_adjclose_alias_and_input_not_mutated():
    frame, dates = fixture()
    frame = frame.rename(columns={"Adj Close": "AdjClose"})
    original = frame.copy(deep=True)
    assert list(calculate(frame, dates).values()) == [0.] * 3
    pd.testing.assert_frame_equal(frame, original)


def test_conflicting_adjusted_aliases_are_missing_without_mutating_input():
    frame, dates = fixture()
    frame["AdjClose"] = frame["Adj Close"]
    frame.loc[dates[-1], "AdjClose"] = 1.
    original = frame.copy(deep=True)
    assert all(pd.isna(v) for v in calculate(frame, dates).values())
    pd.testing.assert_frame_equal(frame, original)


def test_nullable_missing_close_remains_missing():
    frame, dates = fixture()
    frame["Adj Close"] = frame["Adj Close"].astype("Float64")
    frame.loc[dates[-1], "Adj Close"] = pd.NA
    assert all(pd.isna(v) for v in calculate(frame, dates).values())


def test_calendar_absent_duplicate_or_target_not_a_session_is_missing():
    frame, dates = fixture()
    for calendar in [None, dates.append(dates[-1:]), dates[:-1]]:
        assert all(pd.isna(v) for v in drawdown_fields(frame, dates[-1], calendar).values())


def test_non_session_row_or_invalid_index_is_missing():
    frame, dates = fixture()
    weekend = dates[-1] - pd.Timedelta(days=5)
    while weekend.weekday() < 5:
        weekend -= pd.Timedelta(days=1)
    bad = pd.DataFrame({"Adj Close": [100.]}, index=[weekend])
    assert all(pd.isna(v) for v in calculate(pd.concat([frame, bad]), dates).values())
    bad.index = ["invalid"]
    assert all(pd.isna(v) for v in calculate(pd.concat([frame, bad]), dates).values())
