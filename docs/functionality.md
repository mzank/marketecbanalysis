# Functional Overview

The `marketecbanalysis` toolkit is designed to streamline the process of retrieving, caching, and analyzing financial market data. It bridges the gap between raw data providers and actionable financial insights by providing a robust framework for performance metrics and visualization.

## Core Workflow

The project follows a structured data processing sequence:

1.  **Data Fetching**: Interface with Yahoo Finance (`yfinance`) to retrieve historical price data (adjusted close where available).
2.  **Local Caching**: Persistence layer using Parquet files to minimize network requests and improve performance.
3.  **Asset Modeling**: Encapsulation of raw data into high-level `Asset` objects that handle statistical calculations.
4.  **Analysis**: Computation of key performance indicators like CAGR, Volatility, and Drawdowns.
5.  **Visualization**: Generation of multi-panel charts for visual correlation and trend analysis.

For ECB deposit analysis, the workflow is: fetch/cache the ECB deposit facility rate series, then calculate accrued interest over a configured period.

---

## Data Acquisition & Caching

The toolkit uses a "Fetch-Through" cache strategy managed by the `CacheManager`:

- **Local Storage**: Data is stored in the `cache_history/` directory using the Apache Parquet format (via `pyarrow`), providing high compression and fast read/write speeds.
- **Asset cache validation**: For Yahoo Finance price data, the system compares the newest observation in the cached data with the most recent business day. If that observation is more than `CACHE_MAX_AGE` (default: 1 day) behind, the data is refreshed on the next request.
- **ECB cache validation**: ECB deposit-rate series use file-age freshness (`CACHE_MAX_AGE`), since the series is not evaluated against market business-day observations.
- **Concurrent Fetching**: When loading multiple tickers, the `DataFetcher` utilizes a thread pool (`MAX_WORKERS`) to download data in parallel, significantly reducing wait times.

## Performance Metrics

The `Asset` class computes several critical financial metrics:

- **Returns**: Simple and cumulative returns for various frequencies (Daily, Monthly, Yearly).
- **Risk Metrics**:
  - **Volatility**: Annualized standard deviation of returns.
  - **Maximum Drawdown**: The peak-to-trough decline during a specific period.
  - **Autocorrelation**: Lag-1 autocorrelation of period returns (e.g. monthly when using month-end frequency).
  - **Rolling Metrics**: Rolling volatility and Sharpe ratio (default 126-day window) to visualize risk evolution over time.
- **Growth Metrics**: Compound Annual Growth Rate (CAGR) and total cumulative returns.

## Visualization Engine

The toolkit generates a comprehensive five-panel chart for each asset:

1.  **Price Chart**: Raw closing prices, with optional logarithmic scaling.
2.  **Cumulative Returns**: Growth of a hypothetical $1 investment.
3.  **Drawdown Map**: Visualizes the depth and duration of "underwater" periods.
4.  **Rolling Volatility**: Tracks changes in asset risk profile over time.
5.  **Rolling Sharpe Ratio**: Displays the risk-adjusted return trend.

These plots can be displayed interactively or saved to disk via the Python API.

## ECB Deposit Rates & Interest

The toolkit can load the ECB deposit facility rate (ECB Data Portal series `FM/D.U2.EUR.4F.KR.DFR.LEV` by default) and compute accrued interest on a cash balance.

- **Source & caching**: `DepositRateSeries.fetch()` downloads CSV data from the ECB Data Portal (`format=csvdata`) and stores it in `cache_history/` as Parquet via a `CacheManager`. Cache keys are URL-specific (`ecb_deposit_facility_rate_<hash>`), so different series URLs do not collide.
- **Freshness**: ECB freshness is based on cache file age (`is_cache_file_fresh` / mtime) and `CACHE_MAX_AGE` (default: 1 day). This differs from asset prices, whose freshness is based on the newest cached observation relative to the latest business day (`is_price_data_fresh`).
- **Input data**: rate data must contain `TIME_PERIOD` and `OBS_VALUE` (annual rate in percent). Invalid dates/values are dropped; duplicate dates keep the last observation. If no usable data is available or a download/parse fails, fetching returns `None` (a stale cache is not overwritten on refetch failure).
- **Interest calculation**: `calculate_daily_interest()` accrues interest daily as `balance * (rate / 100) / day_count` (default `day_count=365`). Interest is not compounded intra-month; on the first day of the next month the previous month's accrued interest is credited net of `tax_rate` (default 25%). Rates are carried forward over missing days and backfilled when a period starts before the first observation.
- **Monthly deposits/withdrawals & output**: `withdrawal_amount` is subtracted on `withdrawal_day` each month and `deposit_amount` is added on `deposit_day` each month (default day 1), both before that day's interest. The result is a daily DataFrame indexed by `date` with `rate`, `daily_interest`, `tax`, `withdrawal`, `deposit`, `balance_change`, `balance`, `cumulative_interest`, `cumulative_tax`, `cumulative_withdrawals`, `cumulative_deposits`, and `net_interest` (monetary columns rounded to 2 decimals). Invalid inputs (negative amounts, invalid day/rates, inverted dates, empty/invalid rate data) raise `ValueError`.
- **One-off balance changes**: `balance_changes` accepts `(date, amount)` tuples; positive amounts are added and negative amounts reduce the balance. Changes are applied on their date before that day's interest is accrued, after monthly interest crediting/taxing, withdrawals, and deposits. Entries with the same date are summed, dates outside the period are ignored, and a negative resulting balance is allowed. The signed amount applied on each day appears in `balance_change`.

See `examples/example_ecb_rate_monthly_withdrawals.py` for a principal with monthly withdrawals, and `examples/example_ecb_rate_transaction_account.py` for a transaction account with one-off dated balance changes. The `print_month_starts()` and `print_period_summary()` tables add `Net int. added` (prior-month interest credited net of tax) plus `Deposits (prev)` and `Withdrawals (prev)` (recurring and one-off cash flows from the prior month). `Dep. cum. (monthly)` and `Wd. cum. (monthly)` report cumulative periodic monthly deposits and withdrawals only, excluding one-off `balance_changes`.

## Interface Options

### Command Line Interface (CLI)
Designed for quick checks and terminal-based analysis. It prints a summarized text report of an asset's performance directly in the console and saves a multi-panel PDF chart (`Stats_<ticker>.pdf`) to the current working directory. The CLI currently covers asset analysis; ECB deposit-rate/interest workflows are available via the Python API.

### Python API
Designed for integration into larger research projects or Jupyter notebooks. It offers full programmatic access to `Asset`, `DataFetcher`, `DepositRateSeries`, and `calculate_daily_interest` (plus `print_month_starts`/`print_period_summary`) for custom data manipulation and reporting.
