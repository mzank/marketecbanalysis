"""
Example script: ECB deposit interest for a transaction account.

This example demonstrates how to use the ``marketecbanalysis`` package
to load ECB deposit facility rate data, compute accrued interest on an
opening balance with one-off dated deposits and withdrawals, and print
interest summaries. No recurring monthly withdrawal is configured.

The script performs the following steps:

1. Configures the opening balance, period, and dated balance changes.
2. Downloads and caches ECB deposit facility rate data.
3. Prints the latest available ECB deposit rate.
4. Prints month-start balances with prior-month interest and
   cash flows, cumulative monthly deposits/withdrawals, and a
   period summary.

Output is printed to stdout.
"""

import pandas as pd

from marketecbanalysis import (
    CacheManager,
    DepositRateSeries,
    calculate_daily_interest,
    print_month_starts,
    print_period_summary,
)
from marketecbanalysis.config import DEPOSIT_RATE_URL


def print_latest_rate(data: pd.DataFrame) -> None:
    """Print the most recent rate and its date."""
    latest_rate = data["OBS_VALUE"].iloc[-1]
    latest_date = data["TIME_PERIOD"].iloc[-1]
    print(f"Latest ECB deposit rate: {latest_rate} %")
    print(f"Latest rate date: {latest_date}")


def main() -> None:
    """
    Run an ECB deposit interest calculation for a transaction account.

    The function loads ECB deposit rate data, starts from the configured
    opening balance, applies one-off balance changes on their dates, and
    computes daily accrued interest and summary tables including tax.
    There is no recurring monthly withdrawal.
    """
    # Opening balance resulting from earlier account activity.
    principal = 3_712.02
    start_date = "2026-01-01"
    end_date = "2026-12-19"
    # No recurring monthly withdrawal; use balance_changes for postings.
    withdrawal_amount = 0.0
    balance_changes = [
        ("2026-04-03", -8.61),  # withdrawal
        ("2026-06-04", -283.54),  # withdrawal
        ("2026-06-15", 557.07),  # deposit
    ]

    series = DepositRateSeries(
        url=DEPOSIT_RATE_URL,
        label="ECB deposit facility rate",
        cache_manager=CacheManager(),
    )
    series.fetch()
    if series.df is None:
        print("No ECB deposit rate data available.")
        return

    print_latest_rate(series.df)
    print("------------------------------------------------")

    result = calculate_daily_interest(
        principal,
        series.df,
        start_date,
        end_date,
        withdrawal_amount=withdrawal_amount,
        balance_changes=balance_changes,
    )

    print_month_starts(result)
    print("------------------------------------------------")

    print_period_summary(result)
    print("------------------------------------------------")


if __name__ == "__main__":
    main()
