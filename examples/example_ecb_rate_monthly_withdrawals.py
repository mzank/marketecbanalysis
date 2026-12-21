"""
Example script: ECB deposit interest with monthly withdrawals.

This example demonstrates how to use the ``marketecbanalysis`` package
to load ECB deposit facility rate data, compute accrued interest on a
principal with monthly withdrawals, and print interest summaries.

The script performs the following steps:

1. Configures the calculation parameters.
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
    Run an ECB deposit interest calculation with monthly withdrawals.

    The function loads ECB deposit rate data, computes daily accrued
    interest for the configured principal and period, including a
    monthly withdrawal, and prints summary tables with tax and withdrawals.
    """
    principal = 67_500.0
    start_date = "2022-08-06"
    end_date = "2027-04-19"
    withdrawal_amount = 1250.0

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
    )

    print_month_starts(result)
    print("------------------------------------------------")

    print_period_summary(result)
    print("------------------------------------------------")


if __name__ == "__main__":
    main()
