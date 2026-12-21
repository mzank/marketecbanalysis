"""
Unit tests for deposit rate interest calculation.

These tests verify the core ECB deposit interest logic in isolation:
daily accrual, monthly crediting/taxing, withdrawals, one-off balance
changes, rate normalization, output schema, and input validation.
"""

from typing import cast

import pandas as pd
import pytest

from marketecbanalysis.deposit_rate import (
    _add_prior_month_columns,
    calculate_daily_interest,
)


def _rate_df(rows: list[tuple[str, float | str]]) -> pd.DataFrame:
    """Build a minimal ECB rate DataFrame."""
    return pd.DataFrame(rows, columns=["TIME_PERIOD", "OBS_VALUE"])


def test_calculate_daily_interest_accrues_without_intra_month_compounding() -> None:
    """Interest accrues daily and is credited only on the next month start."""
    data = _rate_df([("2024-01-01", 3.65)])
    result = calculate_daily_interest(
        principal=1000.0,
        data=data,
        start_date="2024-01-01",
        end_date="2024-02-01",
        day_count=365,
        tax_rate=0.0,
    )

    jan_rows = result.loc[pd.Timestamp("2024-01-01") : pd.Timestamp("2024-01-31")]
    assert (jan_rows["balance"] == 1000.0).all()
    assert (jan_rows["daily_interest"] == 0.1).all()
    assert (jan_rows["tax"] == 0.0).all()
    assert (jan_rows["withdrawal"] == 0.0).all()
    assert jan_rows["cumulative_interest"].iloc[-1] == pytest.approx(3.1)

    feb1 = result.loc[pd.Timestamp("2024-02-01")]
    # January interest (3.10) credited on Feb 1, then Feb 1 interest accrues.
    # Monetary columns are rounded to 2 decimals in the result.
    assert feb1["balance"] == 1003.10
    assert feb1["tax"] == 0.0
    assert feb1["daily_interest"] == 0.1
    assert feb1["cumulative_interest"] == 3.2
    assert feb1["net_interest"] == 3.2


def test_calculate_daily_interest_credits_tax_net_on_month_start() -> None:
    """Monthly credit is net of tax on the previous month's accrued interest."""
    # April has 30 days: 30 * (1000 * 3.65 / 100 / 365) = 3.0 interest.
    data = _rate_df([("2024-04-01", 3.65)])
    result = calculate_daily_interest(
        principal=1000.0,
        data=data,
        start_date="2024-04-01",
        end_date="2024-05-01",
        day_count=365,
        tax_rate=0.25,
    )

    may1 = result.loc[pd.Timestamp("2024-05-01")]
    assert may1["tax"] == 0.75
    assert may1["cumulative_tax"] == 0.75
    # 1000 + 3.00 credited interest - 0.75 tax
    assert may1["balance"] == 1002.25
    # Daily interest on May 1 uses post-credit, post-tax balance (rounded in output).
    assert may1["daily_interest"] == round(1002.25 * 3.65 / 100 / 365, 2)
    assert may1["cumulative_interest"] == round(3.0 + 1002.25 * 3.65 / 100 / 365, 2)
    assert may1["net_interest"] == round(may1["cumulative_interest"] - 0.75, 2)


def test_calculate_daily_interest_applies_withdrawal_on_configured_day() -> None:
    """Withdrawal reduces balance before that day's interest is accrued."""
    data = _rate_df([("2024-01-01", 3.65)])
    result = calculate_daily_interest(
        principal=1000.0,
        data=data,
        start_date="2024-01-01",
        end_date="2024-01-21",
        day_count=365,
        tax_rate=0.0,
        withdrawal_amount=100.0,
        withdrawal_day=20,
    )

    day19 = result.loc[pd.Timestamp("2024-01-19")]
    day20 = result.loc[pd.Timestamp("2024-01-20")]
    day21 = result.loc[pd.Timestamp("2024-01-21")]

    assert day19["balance"] == 1000.0
    assert day19["withdrawal"] == 0.0
    assert day19["daily_interest"] == 0.1

    assert day20["withdrawal"] == 100.0
    assert day20["balance"] == 900.0
    assert day20["daily_interest"] == pytest.approx(0.09)
    assert day20["cumulative_withdrawals"] == 100.0

    assert day21["balance"] == 900.0
    assert day21["daily_interest"] == pytest.approx(0.09)
    assert day21["cumulative_withdrawals"] == 100.0


def test_calculate_daily_interest_month_start_credits_before_withdrawal() -> None:
    """On day 1, prior-month interest is credited/taxed before withdrawal."""
    # April has 30 days. Balance after Apr 1 withdrawal is 9500.
    # 30 * (9500 * 3.65 / 100 / 365) = 28.5 interest in April.
    data = _rate_df([("2024-04-01", 3.65)])
    result = calculate_daily_interest(
        principal=10000.0,
        data=data,
        start_date="2024-04-01",
        end_date="2024-05-01",
        day_count=365,
        tax_rate=0.2,
        withdrawal_amount=500.0,
        withdrawal_day=1,
    )

    apr1 = result.loc[pd.Timestamp("2024-04-01")]
    assert apr1["tax"] == 0.0
    assert apr1["withdrawal"] == 500.0
    assert apr1["balance"] == 9500.0
    assert apr1["daily_interest"] == pytest.approx(0.95)

    may1 = result.loc[pd.Timestamp("2024-05-01")]
    # Credit/tax first: 9500 + 28.5 - 5.7 = 9522.8, then withdrawal => 9022.8.
    assert may1["tax"] == 5.7
    assert may1["withdrawal"] == 500.0
    assert may1["balance"] == 9022.8
    assert may1["daily_interest"] == round(9022.8 * 3.65 / 100 / 365, 2)
    assert may1["cumulative_tax"] == 5.7
    assert may1["cumulative_withdrawals"] == 1000.0


def test_calculate_daily_interest_applies_monthly_deposit_before_interest() -> None:
    """Monthly deposit increases balance before that day's interest is accrued."""
    data = _rate_df([("2024-01-01", 3.65)])
    result = calculate_daily_interest(
        principal=1000.0,
        data=data,
        start_date="2024-01-01",
        end_date="2024-02-01",
        day_count=365,
        tax_rate=0.0,
        deposit_amount=100.0,
        deposit_day=15,
    )

    day14 = result.loc[pd.Timestamp("2024-01-14")]
    day15 = result.loc[pd.Timestamp("2024-01-15")]
    feb1 = result.loc[pd.Timestamp("2024-02-01")]

    assert day14["deposit"] == 0.0
    assert day14["balance"] == 1000.0
    assert day14["cumulative_deposits"] == 0.0

    assert day15["deposit"] == 100.0
    assert day15["balance"] == 1100.0
    assert day15["daily_interest"] == pytest.approx(round(1100.0 * 3.65 / 100 / 365, 2))
    assert day15["cumulative_deposits"] == 100.0

    assert feb1["deposit"] == 0.0
    assert feb1["cumulative_deposits"] == 100.0


def test_calculate_daily_interest_applies_deposit_after_withdrawal_on_same_day() -> (
    None
):
    """On a shared day, withdrawal is applied before deposit and interest."""
    data = _rate_df([("2024-01-01", 3.65)])
    result = calculate_daily_interest(
        principal=1000.0,
        data=data,
        start_date="2024-01-01",
        end_date="2024-01-01",
        day_count=365,
        tax_rate=0.0,
        withdrawal_amount=200.0,
        withdrawal_day=1,
        deposit_amount=50.0,
        deposit_day=1,
    )

    jan1 = result.loc[pd.Timestamp("2024-01-01")]
    assert jan1["withdrawal"] == 200.0
    assert jan1["deposit"] == 50.0
    assert jan1["balance"] == 850.0
    assert jan1["daily_interest"] == pytest.approx(round(850.0 * 3.65 / 100 / 365, 2))
    assert jan1["cumulative_withdrawals"] == 200.0
    assert jan1["cumulative_deposits"] == 50.0


def test_calculate_daily_interest_applies_positive_change_before_interest() -> None:
    """Deposits increase the balance before that day's interest is accrued."""
    data = _rate_df([("2024-01-01", 3.65)])
    result = calculate_daily_interest(
        principal=1000.0,
        data=data,
        start_date="2024-01-01",
        end_date="2024-01-03",
        day_count=365,
        tax_rate=0.0,
        balance_changes=[("2024-01-02", 1000.0)],
    )

    jan1 = result.loc[pd.Timestamp("2024-01-01")]
    jan2 = result.loc[pd.Timestamp("2024-01-02")]
    jan3 = result.loc[pd.Timestamp("2024-01-03")]

    assert jan1["balance_change"] == 0.0
    assert jan1["daily_interest"] == 0.1

    assert jan2["balance_change"] == 1000.0
    assert jan2["balance"] == 2000.0
    assert jan2["daily_interest"] == pytest.approx(0.2)

    assert jan3["balance_change"] == 0.0
    assert jan3["daily_interest"] == pytest.approx(0.2)


def test_calculate_daily_interest_applies_negative_change() -> None:
    """Reductions lower the interest basis and may make the balance negative."""
    data = _rate_df([("2024-01-01", 3.65)])
    result = calculate_daily_interest(
        principal=1000.0,
        data=data,
        start_date="2024-01-01",
        end_date="2024-01-02",
        day_count=365,
        tax_rate=0.0,
        balance_changes=[("2024-01-02", -1500.0)],
    )

    jan2 = result.loc[pd.Timestamp("2024-01-02")]
    assert jan2["balance_change"] == -1500.0
    assert jan2["balance"] == -500.0
    assert jan2["daily_interest"] == pytest.approx(-0.05)


def test_calculate_daily_interest_sums_changes_and_ignores_out_of_range() -> None:
    """Same-day entries are summed and changes outside the period are ignored."""
    data = _rate_df([("2024-01-01", 3.65)])
    result = calculate_daily_interest(
        principal=1000.0,
        data=data,
        start_date="2024-01-01",
        end_date="2024-01-03",
        day_count=365,
        tax_rate=0.0,
        balance_changes=[
            ("2023-12-31", 10_000.0),
            ("2024-01-02", 200.0),
            ("2024-01-02", -50.0),
            ("2024-01-04", 10_000.0),
        ],
    )

    jan2 = result.loc[pd.Timestamp("2024-01-02")]
    assert jan2["balance_change"] == 150.0
    assert jan2["balance"] == 1150.0
    assert jan2["daily_interest"] == pytest.approx(round(1150.0 * 3.65 / 100 / 365, 2))
    assert pd.Timestamp("2024-01-04") not in result.index


def test_calculate_daily_interest_applies_change_after_monthly_events() -> None:
    """One-off changes are applied after monthly credit/tax and withdrawal."""
    data = _rate_df([("2024-04-01", 3.65)])
    result = calculate_daily_interest(
        principal=10000.0,
        data=data,
        start_date="2024-04-01",
        end_date="2024-05-01",
        day_count=365,
        tax_rate=0.2,
        withdrawal_amount=500.0,
        withdrawal_day=1,
        balance_changes=[("2024-05-01", 1000.0)],
    )

    may1 = result.loc[pd.Timestamp("2024-05-01")]
    assert may1["tax"] == 5.7
    assert may1["withdrawal"] == 500.0
    assert may1["balance_change"] == 1000.0
    assert may1["balance"] == 10022.8
    assert may1["daily_interest"] == pytest.approx(round(10022.8 * 3.65 / 100 / 365, 2))


def test_calculate_daily_interest_normalizes_balance_change_timestamps() -> None:
    """Changes with a time component apply on their calendar day."""
    data = _rate_df([("2024-01-01", 3.65)])
    result = calculate_daily_interest(
        principal=1000.0,
        data=data,
        start_date="2024-01-01",
        end_date="2024-01-03",
        day_count=365,
        tax_rate=0.0,
        balance_changes=[
            ("2024-01-02 14:30:00", 100.0),
            (pd.Timestamp("2024-01-03 08:15:00"), -50.0),
        ],
    )

    jan1 = result.loc[pd.Timestamp("2024-01-01")]
    jan2 = result.loc[pd.Timestamp("2024-01-02")]
    jan3 = result.loc[pd.Timestamp("2024-01-03")]

    assert jan1["balance_change"] == 0.0
    assert jan1["balance"] == 1000.0
    assert jan2["balance_change"] == 100.0
    assert jan2["balance"] == 1100.0
    assert jan3["balance_change"] == -50.0
    assert jan3["balance"] == 1050.0


def test_calculate_daily_interest_clamps_monthly_events_to_last_day() -> None:
    """Day-31 events are applied on the last day of shorter months."""
    data = _rate_df([("2025-01-01", 3.65)])
    result = calculate_daily_interest(
        principal=1000.0,
        data=data,
        start_date="2025-01-01",
        end_date="2025-03-01",
        day_count=365,
        tax_rate=0.0,
        withdrawal_amount=100.0,
        withdrawal_day=31,
        deposit_amount=50.0,
        deposit_day=31,
    )

    for day in ("2025-01-30", "2025-02-27", "2025-03-01"):
        row = result.loc[pd.Timestamp(day)]
        assert row["withdrawal"] == 0.0
        assert row["deposit"] == 0.0

    jan31 = result.loc[pd.Timestamp("2025-01-31")]
    assert jan31["withdrawal"] == 100.0
    assert jan31["deposit"] == 50.0
    assert jan31["balance"] == 950.0

    feb28 = result.loc[pd.Timestamp("2025-02-28")]
    assert feb28["withdrawal"] == 100.0
    assert feb28["deposit"] == 50.0
    assert feb28["balance"] == pytest.approx(903.1)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (("not-a-date", 100.0), "balance change date or amount is invalid"),
        ((None, 100.0), "balance change date or amount is invalid"),
        (("2024-01-02", "not-a-number"), "balance change date or amount is invalid"),
        (("2024-01-02", float("nan")), "balance change date or amount is invalid"),
    ],
)
def test_calculate_daily_interest_rejects_invalid_balance_changes(
    change: tuple[object, object], message: str
) -> None:
    """Invalid balance change dates or amounts raise ValueError."""
    data = _rate_df([("2024-01-01", 3.0)])
    with pytest.raises(ValueError, match=message):
        calculate_daily_interest(
            principal=100.0,
            data=data,
            start_date="2024-01-01",
            end_date="2024-01-02",
            balance_changes=[change],  # type: ignore[list-item]
        )


def test_calculate_daily_interest_carries_rate_forward_over_missing_days() -> None:
    """Missing calendar days use the last known rate."""
    data = _rate_df([("2024-01-01", 4.0), ("2024-01-03", 5.0)])
    result = calculate_daily_interest(
        principal=100.0,
        data=data,
        start_date="2024-01-01",
        end_date="2024-01-03",
        day_count=365,
        tax_rate=0.0,
    )

    assert result.loc[pd.Timestamp("2024-01-01"), "rate"] == 4.0
    assert result.loc[pd.Timestamp("2024-01-02"), "rate"] == 4.0
    assert result.loc[pd.Timestamp("2024-01-03"), "rate"] == 5.0


def test_calculate_daily_interest_backfills_when_period_starts_before_first_rate() -> (
    None
):
    """A period starting before the first observation uses the first rate."""
    data = _rate_df([("2024-01-05", 3.0)])
    result = calculate_daily_interest(
        principal=100.0,
        data=data,
        start_date="2024-01-01",
        end_date="2024-01-02",
        day_count=365,
        tax_rate=0.0,
    )

    assert (result["rate"] == 3.0).all()
    assert len(result) == 2


def test_calculate_daily_interest_uses_last_duplicate_rate_and_ignores_invalid_rows() -> (
    None
):
    """Duplicate dates keep the last value; invalid rows are ignored."""
    data = pd.DataFrame(
        {
            "TIME_PERIOD": ["2024-01-01", "2024-01-01", "not-a-date", "2024-01-02"],
            "OBS_VALUE": [2.0, 4.0, 9.0, "bad"],
        }
    )
    result = calculate_daily_interest(
        principal=100.0,
        data=data,
        start_date="2024-01-01",
        end_date="2024-01-01",
        day_count=365,
        tax_rate=0.0,
    )

    assert len(result) == 1
    assert result.loc[pd.Timestamp("2024-01-01"), "rate"] == 4.0


def test_prior_month_columns_report_net_interest_and_cash_flows() -> None:
    """Month-start rows expose prior-month net interest and cash flows."""
    data = _rate_df([("2024-01-01", 3.65)])
    result = calculate_daily_interest(
        principal=1000.0,
        data=data,
        start_date="2024-01-01",
        end_date="2024-02-01",
        day_count=365,
        tax_rate=0.25,
        deposit_amount=100.0,
        deposit_day=15,
        withdrawal_amount=50.0,
        withdrawal_day=20,
        balance_changes=[("2024-01-25", 25.0), ("2024-01-26", -10.0)],
    )

    enriched = _add_prior_month_columns(result)
    february = enriched.loc[pd.Timestamp("2024-02-01")]
    expected_tax = cast(float, result.loc[pd.Timestamp("2024-02-01"), "tax"])
    expected_gross = cast(
        float, result.loc[pd.Timestamp("2024-01-31"), "cumulative_interest"]
    )

    assert february["prior_month_net_interest"] == pytest.approx(
        round(expected_gross - expected_tax, 2)
    )
    assert february["prior_month_deposits"] == 125.0
    assert february["prior_month_withdrawals"] == 60.0

    january = enriched.loc[pd.Timestamp("2024-01-01")]
    assert january["prior_month_net_interest"] == 0.0
    assert january["prior_month_deposits"] == 0.0
    assert january["prior_month_withdrawals"] == 0.0


def test_calculate_daily_interest_returns_expected_schema_and_rounding() -> None:
    """Result has the documented schema and rounded monetary columns."""
    data = _rate_df([("2024-01-01", 3.33)])
    result = calculate_daily_interest(
        principal=1234.56,
        data=data,
        start_date="2024-01-01",
        end_date="2024-01-03",
        day_count=365,
        tax_rate=0.0,
    )

    assert result.index.name == "date"
    assert list(result.columns) == [
        "rate",
        "daily_interest",
        "tax",
        "withdrawal",
        "deposit",
        "balance_change",
        "balance",
        "cumulative_interest",
        "cumulative_tax",
        "cumulative_withdrawals",
        "cumulative_deposits",
        "net_interest",
    ]
    assert len(result) == 3
    assert result.index[0] == pd.Timestamp("2024-01-01")
    assert result.index[-1] == pd.Timestamp("2024-01-03")

    money_columns = [
        "daily_interest",
        "tax",
        "withdrawal",
        "deposit",
        "balance_change",
        "balance",
        "cumulative_interest",
        "cumulative_tax",
        "cumulative_withdrawals",
        "cumulative_deposits",
        "net_interest",
    ]
    for column in money_columns:
        rounded = result[column].round(2)
        pd.testing.assert_series_equal(result[column], rounded, check_names=False)


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"principal": -1}, "principal must be non-negative"),
        ({"day_count": 0}, "day_count must be positive"),
        ({"day_count": -1}, "day_count must be positive"),
        ({"tax_rate": -0.01}, "tax_rate must be between 0 and 1"),
        ({"tax_rate": 1.01}, "tax_rate must be between 0 and 1"),
        ({"withdrawal_amount": -1}, "withdrawal_amount must be non-negative"),
        ({"withdrawal_day": 0}, "withdrawal_day must be between 1 and 31"),
        ({"withdrawal_day": 32}, "withdrawal_day must be between 1 and 31"),
        ({"deposit_amount": -1}, "deposit_amount must be non-negative"),
        ({"deposit_day": 0}, "deposit_day must be between 1 and 31"),
        ({"deposit_day": 32}, "deposit_day must be between 1 and 31"),
    ],
)
def test_calculate_daily_interest_rejects_invalid_inputs(
    kwargs: dict[str, float | int], message: str
) -> None:
    """Invalid numeric arguments raise ValueError."""
    data = _rate_df([("2024-01-01", 3.0)])
    base: dict[str, object] = {
        "principal": 100.0,
        "data": data,
        "start_date": "2024-01-01",
        "end_date": "2024-01-02",
        "day_count": 365,
        "tax_rate": 0.25,
        "withdrawal_amount": 0.0,
        "withdrawal_day": 20,
        "deposit_amount": 0.0,
        "deposit_day": 1,
    }
    base.update(kwargs)

    with pytest.raises(ValueError, match=message):
        calculate_daily_interest(**base)  # type: ignore[arg-type]


def test_calculate_daily_interest_rejects_inverted_date_range() -> None:
    """Start date after end date is rejected."""
    data = _rate_df([("2024-01-01", 3.0)])
    with pytest.raises(ValueError, match="start_date must be on or before end_date"):
        calculate_daily_interest(
            principal=100.0,
            data=data,
            start_date="2024-01-02",
            end_date="2024-01-01",
        )


@pytest.mark.parametrize(
    "data",
    [
        pd.DataFrame(columns=["TIME_PERIOD", "OBS_VALUE"]),
        pd.DataFrame({"TIME_PERIOD": ["bad"], "OBS_VALUE": ["also bad"]}),
        pd.DataFrame({"TIME_PERIOD": [None], "OBS_VALUE": [3.0]}),
    ],
)
def test_calculate_daily_interest_rejects_empty_or_invalid_rate_data(
    data: pd.DataFrame,
) -> None:
    """Missing or invalid rate observations are rejected."""
    with pytest.raises(ValueError, match="data contains no valid rate observations"):
        calculate_daily_interest(
            principal=100.0,
            data=data,
            start_date="2024-01-01",
            end_date="2024-01-02",
        )
