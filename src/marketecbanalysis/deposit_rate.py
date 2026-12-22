"""
ECB deposit facility rate series download and caching.

This module defines DepositRateSeries, which encapsulates downloading,
caching, and access to the ECB deposit facility rate series.
"""

import math
from collections.abc import Sequence
from hashlib import sha256
from io import StringIO

import pandas as pd
import requests
from pandas._typing import TimestampConvertibleTypes

from .cachemanager import CacheManager
from .config import ECB_CACHE_NAME, REQUEST_TIMEOUT


def _ecb_cache_key(url: str) -> str:
    """Return a stable cache key for an ECB deposit rate series URL."""
    url_hash = sha256(url.encode("utf-8")).hexdigest()[:12]
    return f"{ECB_CACHE_NAME}_{url_hash}"


def _normalize_rate_data(data: pd.DataFrame) -> pd.DataFrame:
    """Normalize ECB rate rows to sorted, unique TIME_PERIOD/OBS_VALUE data."""
    if "TIME_PERIOD" not in data.columns or "OBS_VALUE" not in data.columns:
        return pd.DataFrame(columns=["TIME_PERIOD", "OBS_VALUE"])

    normalized = (
        data[["TIME_PERIOD", "OBS_VALUE"]]
        .assign(
            TIME_PERIOD=lambda d: pd.to_datetime(
                d["TIME_PERIOD"], errors="coerce", format="mixed"
            ),
            OBS_VALUE=lambda d: pd.to_numeric(d["OBS_VALUE"], errors="coerce"),
        )
        .dropna(subset=["TIME_PERIOD", "OBS_VALUE"])
        .drop_duplicates(subset="TIME_PERIOD", keep="last")
        .sort_values("TIME_PERIOD")
        .reset_index(drop=True)
    )
    return normalized


def _effective_day(date: pd.Timestamp, day: int) -> int:
    """Return ``day`` clamped to the last day of ``date``'s month."""
    return min(day, date.days_in_month)


class DepositRateSeries:
    """Represent the ECB deposit facility rate series with local caching."""

    def __init__(
        self,
        url: str,
        label: str,
        cache_manager: CacheManager,
    ) -> None:
        """Initialize a DepositRateSeries instance.

        Parameters
        ----------
        url : str
            ECB Data Portal series URL.
        label : str
            Human-readable name for the series.
        cache_manager : CacheManager
            Instance responsible for loading and saving cached data.
        """

        self.url = url
        self.label = label
        self.cache_manager = cache_manager
        self.df: pd.DataFrame | None = None

    def fetch(self) -> pd.DataFrame | None:
        """Fetch the ECB deposit facility rate series.

        The method first attempts to load cached data. If no valid or
        fresh cache is available, data is downloaded from the ECB Data
        Portal. When a refresh fails but stale cached data exists, the
        stale cache is returned as a fallback.

        Returns
        -------
        pandas.DataFrame | None
            DataFrame containing the ECB CSV data with ``TIME_PERIOD``
            parsed as datetime. Returns None if no data is available.
        """

        cache_key = _ecb_cache_key(self.url)
        cached = self.cache_manager.load(cache_key)
        if cached is not None and self.cache_manager.is_cache_file_fresh(cache_key):
            self.df = cached
            return self.df

        def _fallback(message: str) -> pd.DataFrame | None:
            print(message)
            if cached is not None:
                print(f"Using stale cached data for {self.label}")
                self.df = cached
                return self.df
            return None

        print(f"Downloading data for {self.label}")
        try:
            response = requests.get(
                self.url,
                params={"format": "csvdata"},
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            return _fallback(f"Failed to download data for {self.label}: {exc}")

        parse_error: Exception | None = None
        try:
            data = pd.read_csv(StringIO(response.text))
        except Exception as exc:
            parse_error = exc
            data = pd.DataFrame()

        data = _normalize_rate_data(data)
        if data.empty:
            detail = f": {parse_error}" if parse_error is not None else ""
            return _fallback(f"No usable data for {self.label}{detail}")

        self.df = data
        self.cache_manager.save(data, cache_key)
        return self.df


def _add_prior_month_columns(data: pd.DataFrame) -> pd.DataFrame:
    """Add prior-month interest and cash-flow columns for month-start reports."""
    enriched = data.copy()
    for column in (
        "prior_month_net_interest",
        "prior_month_deposits",
        "prior_month_withdrawals",
    ):
        enriched[column] = 0.0
    if "cumulative_deposits" not in enriched.columns:
        enriched["cumulative_deposits"] = 0.0
    if enriched.empty:
        return enriched

    index = pd.DatetimeIndex(enriched.index)
    cumulative = (
        enriched["cumulative_interest"]
        if "cumulative_interest" in enriched.columns
        else pd.Series(0.0, index=index)
    )
    tax = enriched["tax"] if "tax" in enriched.columns else pd.Series(0.0, index=index)
    deposits = (
        enriched["deposit"]
        if "deposit" in enriched.columns
        else pd.Series(0.0, index=index)
    )
    withdrawals = (
        enriched["withdrawal"]
        if "withdrawal" in enriched.columns
        else pd.Series(0.0, index=index)
    )
    balance_changes = (
        enriched["balance_change"]
        if "balance_change" in enriched.columns
        else pd.Series(0.0, index=index)
    )

    for date in index[index.day == 1]:
        previous_start = date - pd.offsets.MonthBegin(1)
        previous_end = date - pd.Timedelta(days=1)
        previous_mask = (index >= previous_start) & (index <= previous_end)
        if not previous_mask.any():
            continue

        before_start = index < previous_start
        start_interest = (
            float(cumulative.loc[before_start].iloc[-1]) if before_start.any() else 0.0
        )
        end_interest = float(cumulative.loc[previous_mask].iloc[-1])
        net_interest = round(
            round(end_interest - start_interest, 2) - float(tax.loc[date]), 2
        )

        prior_deposits = float(deposits.loc[previous_mask].sum()) + float(
            balance_changes.loc[previous_mask].clip(lower=0).sum()
        )
        prior_withdrawals = float(withdrawals.loc[previous_mask].sum()) + float(
            -balance_changes.loc[previous_mask].clip(upper=0).sum()
        )

        enriched.loc[date, "prior_month_net_interest"] = round(net_interest, 2)
        enriched.loc[date, "prior_month_deposits"] = round(prior_deposits, 2)
        enriched.loc[date, "prior_month_withdrawals"] = round(prior_withdrawals, 2)

    return enriched


def _print_interest_table(
    data: pd.DataFrame, title: str, note: str | None = None
) -> None:
    """Print the interest table with an optional note before the headings.

    Parameters
    ----------
    data : pd.DataFrame
        Rows to print.
    title : str
        Title printed above the table.
    note : str | None, optional
        Explanatory line printed between the title and column headings.
    """
    print(title)
    if note:
        print(note)
    print(
        f"{'Date':<12}{'Balance':>15}{'Rate %':>8}"
        f"{'Net int. added':>16}{'Int. cum.':>15}{'Tax cum.':>12}"
        f"{'Deposits (prev)':>17}{'Withdrawals (prev)':>20}"
        f"{'Dep. cum. (monthly)':>20}{'Wd. cum. (monthly)':>20}"
    )
    for date, row in data.iterrows():
        print(
            f"{date:%d.%m.%Y}  "
            f"{row['balance']:>15,.2f}"
            f"{row['rate']:>8.2f}"
            f"{row['prior_month_net_interest']:>16,.2f}"
            f"{row['cumulative_interest']:>15,.2f}"
            f"{row['cumulative_tax']:>12,.2f}"
            f"{row['prior_month_deposits']:>17,.2f}"
            f"{row['prior_month_withdrawals']:>20,.2f}"
            f"{row['cumulative_deposits']:>20,.2f}"
            f"{row['cumulative_withdrawals']:>20,.2f}"
        )


def print_period_summary(data: pd.DataFrame) -> None:
    """Print start/end and 1 January / 1 July states with prior-month totals.

    The output notes that ``Net int. added``, ``Deposits (prev)``, and
    ``Withdrawals (prev)`` are values based on the previous month only.
    """
    if data.empty:
        print("No data in the period.")
        return

    index = pd.DatetimeIndex(data.index)
    mask = index.month.isin([1, 7]) & (index.day == 1)
    selected = [index[0], *index[mask], index[-1]]
    # Keep chronological order and avoid duplicates when the start or end date
    # itself falls on 1 January or 1 July.
    state = _add_prior_month_columns(data).loc[list(dict.fromkeys(selected))]

    _print_interest_table(
        state,
        "State at start/end and on 1 January / 1 July",
        note=(
            "'Net int. added', 'Deposits (prev)', and 'Withdrawals (prev)' are "
            "values based on the previous month, i.e., 1 month only."
        ),
    )


def print_month_starts(data: pd.DataFrame) -> None:
    """Print each month's first day with prior-month interest and cash flows.

    The output notes that ``Net int. added``, ``Deposits (prev)``, and
    ``Withdrawals (prev)`` are values based on the previous month only.
    """
    if data.empty:
        print("No data in the period.")
        return

    index = pd.DatetimeIndex(data.index)
    month_starts = index[index.day == 1]
    if month_starts.empty:
        print("No first days of a month in the period.")
        return

    state = _add_prior_month_columns(data).loc[month_starts]
    _print_interest_table(
        state,
        "State on the first day of each month",
        note=(
            "'Net int. added', 'Deposits (prev)', and 'Withdrawals (prev)' are "
            "values based on the previous month, i.e., 1 month only."
        ),
    )


def calculate_daily_interest(
    principal: float,
    data: pd.DataFrame,
    start_date: TimestampConvertibleTypes,
    end_date: TimestampConvertibleTypes,
    day_count: int = 365,
    tax_rate: float = 0.25,
    withdrawal_amount: float = 0.0,
    withdrawal_day: int = 20,
    deposit_amount: float = 0.0,
    deposit_day: int = 1,
    balance_changes: Sequence[tuple[TimestampConvertibleTypes, float]] | None = None,
) -> pd.DataFrame:
    """Compound the daily interest on a principal over a period.

    The ECB deposit facility rate is an annual percentage. The interest
    for a single day is::

        balance * (rate / 100) / day_count

    Interest is not compounded daily. Instead, each day's interest is
    accrued without changing the balance, and the accrued interest is
    credited to the balance only on the first day of the next month,
    net of tax. Within a month, interest is therefore calculated on the
    same balance until a withdrawal reduces it. Rates are carried
    forward over missing days and backfilled when a period starts before
    the first observation, so every calendar day gets a rate.

    On the first day of every month, the interest accrued during the
    previous month is credited to the balance and taxed at
    ``tax_rate``; the tax is deducted at the same time. On
    ``withdrawal_day`` of every month, ``withdrawal_amount`` is
    subtracted from the balance. On ``deposit_day`` of every month,
    ``deposit_amount`` is added to the balance. If either configured day
    does not exist in a month, the event is applied on that month's last
    day. Optional one-off balance changes from ``balance_changes`` are
    applied on their date
    after the monthly credit/tax, withdrawal, and deposit, but before
    that day's interest is accrued. Monthly credited interest, tax,
    withdrawals, deposits, balance changes, and the balance are rounded
    to 2 decimal places; daily interest accrues at full precision
    within the month.

    Parameters
    ----------
    principal : float
        Starting amount.
    data : pd.DataFrame
        DataFrame with the columns ``TIME_PERIOD`` and ``OBS_VALUE``
        (the annual rate in percent), e.g. the DataFrame returned by
        :meth:`DepositRateSeries.fetch`.
    start_date, end_date : TimestampConvertibleTypes
        First and last day of the period (both inclusive).
    day_count : int, default 365
        Day-count basis: 365 for actual/365, 360 for actual/360.
    tax_rate : float, default 0.25
        Tax on the previous month's interest, as a fraction
        (0.25 = 25 %).
    withdrawal_amount : float, default 0.0
        Amount subtracted from the balance each month.
    withdrawal_day : int, default 20
        Day of the month on which the withdrawal is made. If the month has
        fewer days, the withdrawal is made on its last day.
    deposit_amount : float, default 0.0
        Amount added to the balance each month.
    deposit_day : int, default 1
        Day of the month on which the deposit is made. If the month has
        fewer days, the deposit is made on its last day.
    balance_changes : sequence of (date, amount) tuples, optional
        One-off changes to the balance. Positive amounts are added,
        negative amounts reduce the balance. Dates with a time component
        are normalized to midnight and still apply on that calendar day.
        Entries for the same date are summed; dates outside the period are
        ignored. A negative resulting balance is allowed.

    Returns
    -------
    pd.DataFrame
        One row per calendar day, indexed by date, with the columns
        ``rate`` (annual rate in percent), ``daily_interest``, ``tax``,
        ``withdrawal``, ``deposit``, ``balance_change`` (net signed
        one-off change applied on that date), ``balance`` (principal
        plus credited interest, taxes, withdrawals, deposits, and
        balance changes; interest accrued in the current, not yet
        credited month is excluded), ``cumulative_interest``
        (gross interest accrued), ``cumulative_tax``,
        ``cumulative_withdrawals``, ``cumulative_deposits`` and
        ``net_interest``. Monetary columns are rounded to 2 decimal
        places.
    """
    if principal < 0:
        raise ValueError("principal must be non-negative")
    if day_count <= 0:
        raise ValueError("day_count must be positive")
    if not 0 <= tax_rate <= 1:
        raise ValueError("tax_rate must be between 0 and 1")
    if withdrawal_amount < 0:
        raise ValueError("withdrawal_amount must be non-negative")
    if not 1 <= withdrawal_day <= 31:
        raise ValueError("withdrawal_day must be between 1 and 31")
    if deposit_amount < 0:
        raise ValueError("deposit_amount must be non-negative")
    if not 1 <= deposit_day <= 31:
        raise ValueError("deposit_day must be between 1 and 31")

    normalized = _normalize_rate_data(data)
    rates = normalized.set_index("TIME_PERIOD")["OBS_VALUE"]

    if rates.empty:
        raise ValueError("data contains no valid rate observations")

    start = pd.Timestamp(start_date)
    end = pd.Timestamp(end_date)
    if start > end:
        raise ValueError("start_date must be on or before end_date")

    changes: dict[pd.Timestamp, float] = {}
    for change_date, amount in balance_changes or []:
        try:
            change_ts = pd.Timestamp(change_date)
            change_amount = float(amount)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"balance change date or amount is invalid: "
                f"{change_date!r}, {amount!r}"
            ) from exc
        if pd.isna(change_ts) or not math.isfinite(change_amount):
            raise ValueError(
                f"balance change date or amount is invalid: "
                f"{change_date!r}, {amount!r}"
            )
        change_ts = change_ts.normalize()
        if start <= change_ts <= end:
            changes[change_ts] = changes.get(change_ts, 0.0) + change_amount

    # Build a daily index and include the rate history before the start so the
    # last rate before the period can be carried into it.
    daily_index = pd.date_range(start, end, freq="D")
    daily_rates = (
        rates.reindex(rates.index.union(daily_index))
        .sort_index()
        .ffill()
        .bfill()
        .reindex(daily_index)
    )

    # Accrue interest daily without compounding. On the first of each month,
    # credit the prior month's interest to the balance and deduct tax on it.
    # On the configured day of each month (or the last day when it is shorter),
    # subtract the monthly withdrawal and add the monthly deposit. One-off
    # balance changes are applied before the day's interest is accrued.
    balance = round(float(principal), 2)
    month_interest = 0.0
    total_interest = 0.0
    total_tax = 0.0
    total_withdrawn = 0.0
    total_deposited = 0.0
    interests = []
    taxes = []
    withdrawals = []
    deposits = []
    balance_change_values = []
    balances = []
    cumulative_interests = []
    cumulative_taxes = []
    cumulative_withdrawals = []
    cumulative_deposits = []
    net_interests = []

    for date, rate in daily_rates.items():
        ts = pd.Timestamp(str(date))
        tax = 0.0
        if ts.day == 1:
            credited_interest = round(month_interest, 2)
            tax = round(max(credited_interest, 0.0) * tax_rate, 2)
            total_tax += tax
            # Credit the previous month's interest, net of tax.
            balance = round(balance + credited_interest - tax, 2)
            month_interest = 0.0

        withdrawal = 0.0
        if ts.day == _effective_day(ts, withdrawal_day):
            withdrawal = round(withdrawal_amount, 2)
            balance = round(balance - withdrawal, 2)
            total_withdrawn += withdrawal

        deposit = 0.0
        if ts.day == _effective_day(ts, deposit_day):
            deposit = round(deposit_amount, 2)
            balance = round(balance + deposit, 2)
            total_deposited += deposit

        change = round(changes.get(ts, 0.0), 2)
        if change != 0.0:
            balance = round(balance + change, 2)

        interest = balance * rate / 100 / day_count
        month_interest += interest
        total_interest += interest

        interests.append(interest)
        taxes.append(tax)
        withdrawals.append(withdrawal)
        deposits.append(deposit)
        balance_change_values.append(change)
        balances.append(balance)
        cumulative_interests.append(total_interest)
        cumulative_taxes.append(total_tax)
        cumulative_withdrawals.append(total_withdrawn)
        cumulative_deposits.append(total_deposited)
        net_interests.append(total_interest - total_tax)

    result = pd.DataFrame(
        {
            "rate": daily_rates,
            "daily_interest": interests,
            "tax": taxes,
            "withdrawal": withdrawals,
            "deposit": deposits,
            "balance_change": balance_change_values,
            "balance": balances,
            "cumulative_interest": cumulative_interests,
            "cumulative_tax": cumulative_taxes,
            "cumulative_withdrawals": cumulative_withdrawals,
            "cumulative_deposits": cumulative_deposits,
            "net_interest": net_interests,
        },
        index=daily_rates.index,
    )
    result.index.name = "date"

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
    result[money_columns] = result[money_columns].round(2)
    return result
