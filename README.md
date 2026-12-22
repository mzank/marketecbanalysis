# marketecbanalysis

![Python](https://img.shields.io/badge/python-3.12+-blue)
![License](https://img.shields.io/badge/license-Apache%202.0-green)
![Pytest](https://img.shields.io/badge/tests-pytest-blue)
[![Docs](https://img.shields.io/badge/docs-GitHub%20Pages-blue)](https://mzank.github.io/marketecbanalysis/)

Financial asset and ECB deposit-rate analysis toolkit for Python.

 **Documentation:** https://mzank.github.io/marketecbanalysis/

`marketecbanalysis` allows you to download historical price data, cache it locally, compute performance statistics, and generate multi-panel financial charts suitable for analysis and reporting. It also supports loading ECB deposit facility rates and calculating accrued deposit interest.

---

## Table of Contents

- [Features](#features)
- [Caching](#caching)
- [Requirements](#requirements)
- [Installation](#installation)
- [Command Line Usage (CLI)](#command-line-usage-cli)
- [Python API Example](#python-api-example)
- [ECB Deposit Interest Examples](#ecb-deposit-interest-examples)
- [Frequency Parameter](#frequency-parameter)
- [Generated Plots](#generated-plots)
- [Project Structure](#project-structure)
- [Documentation](#documentation)
- [Development](#development)
- [License](#license)

---

## Features

- Download historical data via Yahoo Finance (`yfinance`)
- Download ECB deposit facility rates (ECB Data Portal) with local caching
- Local Parquet-based caching
- Performance metrics:
  - Total return
  - CAGR
  - Volatility
  - Maximum drawdown
  - Autocorrelation
- Deposit interest calculation:
  - Daily accrued interest
  - Monthly crediting with tax
  - Optional monthly deposits
  - Optional monthly withdrawals
  - One-off dated balance changes
- Multi-panel asset visualization
- Concurrent data fetching

---

## Caching

The project uses a local caching mechanism to avoid redundant downloads and improve performance when working with historical data.

### Cache Settings

The caching behavior is controlled by constants in `src/marketecbanalysis/config.py`:

| Setting          | Default Value     | Description                                           |
| ---------------- | ----------------- | ----------------------------------------------------- |
| `CACHE_DIR`      | `"cache_history"` | Directory where cached data is stored.                |
| `CACHE_MAX_AGE`  | `1`               | Max lag/age in days before cached data is refreshed.  |
| `SCHEMA_VERSION` | `"1.0"`           | Version of the cached data schema.                    |
| `PARQUET_ENGINE` | `"pyarrow"`       | Engine used for storing Parquet files.                |
| `MAX_WORKERS`    | `6`               | Maximum number of parallel threads for fetching data. |

ECB deposit-rate settings:

| Setting            | Default                                                                 | Description                          |
| ------------------ | ----------------------------------------------------------------------- | ------------------------------------ |
| `DEPOSIT_RATE_URL` | `https://data-api.ecb.europa.eu/service/data/FM/D.U2.EUR.4F.KR.DFR.LEV` | ECB deposit facility rate series URL |
| `REQUEST_TIMEOUT`  | `30.0`                                                                  | HTTP timeout in seconds              |
| `ECB_CACHE_NAME`   | `"ecb_deposit_facility_rate"`                                           | Cache key base for ECB data          |

*Note:* `MAX_WORKERS` controls the maximum number of concurrent threads when fetching data from Yahoo Finance, improving speed for multiple assets.

### Cache Location

According to the default config, downloaded data is stored locally in the following directory:

```text
cache_history/
```

This directory is created automatically in your working directory if it does not already exist.

### Cache Duration

Cached data is reused while it is within `CACHE_MAX_AGE` (1 day by default); otherwise it is refreshed on the next request. Asset price freshness is based on the newest cached observation relative to the latest business day, while ECB deposit-rate freshness is based on cache file age.

### Disabling Cache

Caching is always enabled by default. There is currently no CLI flag or configuration option to disable it temporarily.

To manually clear the cache, delete the cache directory:

```bash
rm -rf cache_history/
```

---

## Requirements

- Python >= 3.12

---

## Installation

### Install from PyPI

```bash
pip install marketecbanalysis
```

This installs the latest published release and its runtime dependencies. Python 3.12 or newer is required.

### Install from source

```bash
git clone https://github.com/mzank/marketecbanalysis.git
cd marketecbanalysis
pip install -e .
```

### Install with development tools

```bash
pip install -e .[dev]
```

---

## Command Line Usage (CLI)

The CLI downloads data, prints performance statistics per asset, and saves a multi-panel PDF chart to the current working directory. After installation, the CLI command is available:

```bash
marketecbanalysis --tickers "^GSPC" "BTC-USD" "GC=F" --start 2015-01-01
```

### Parameters

| Argument    | Description                         |
| ----------- | ----------------------------------- |
| `--tickers` | One or more asset tickers           |
| `--start`   | Start date (YYYY-MM-DD)             |
| `--end`     | End date (optional, default: today) |
| `--version` | Print the version and exit          |

### Output

For each successfully loaded asset the CLI:

- prints the summary statistics at daily frequency (`"D"`), and
- saves a five-panel chart based on daily data to `Stats_<ticker>.pdf` (for example `Stats_GSPC.pdf` for `^GSPC`) in the current working directory.

The saved chart uses a logarithmic price scale, a 126-period rolling window, and a 2% annual risk-free rate. These settings are fixed; use the Python API below to customize frequency, scaling, and rolling parameters.

### Examples

Single asset:
```bash
marketecbanalysis --tickers "^GSPC" --start 2020-01-01
```
Multiple assets:
```bash
marketecbanalysis --tickers "^GSPC" "^ATX" "BTC-USD" --start 2018-01-01
```
With end date:
```bash
marketecbanalysis --tickers "^GSPC" --start 2010-01-01 --end 2020-01-01
```
Print the installed version (no data is downloaded):
```bash
marketecbanalysis --version
```

---

## Python API Example

```python
from marketecbanalysis import DataFetcher

ticker_config = {
    "^GSPC": {"label": "S&P 500"},
    "BTC-USD": {"label": "Bitcoin"},
}

fetcher = DataFetcher(ticker_config)
assets = fetcher.load_assets()

sp500 = assets["^GSPC"]

sp500.print_asset_stats(
    start_date="2015-01-01",
    end_date="2024-01-01",
    frequency="ME"
)

sp500.plot_asset_stats(
    start_date="2015-01-01",
    end_date="2024-01-01",
    frequency="D",
    log_price=True,
)
```

## ECB Deposit Interest Examples

Both scenarios start by loading the ECB deposit facility rate series. The calculation also supports optional recurring deposits via `deposit_amount` and `deposit_day` (default day 1); deposits are applied before that day's interest and appear in the `deposit` and `cumulative_deposits` columns.

The `print_month_starts()` and `print_period_summary()` tables include the prior month's net interest credited (`Net int. added`) and its deposits and withdrawals (`Deposits (prev)`, `Withdrawals (prev)`). One-off `balance_changes` are counted as deposits or withdrawals in those columns. `Dep. cum. (monthly)` and `Wd. cum. (monthly)` show cumulative recurring monthly deposits and withdrawals only; one-off `balance_changes` are excluded from those cumulative columns.

```python
from marketecbanalysis import (
    CacheManager,
    DepositRateSeries,
    calculate_daily_interest,
    print_month_starts,
    print_period_summary,
)
from marketecbanalysis.config import DEPOSIT_RATE_URL

series = DepositRateSeries(
    url=DEPOSIT_RATE_URL,
    label="ECB deposit facility rate",
    cache_manager=CacheManager(),
)
series.fetch()
```

### Principal with monthly withdrawals

This scenario starts with a principal and withdraws a fixed amount on the configured day of each month:

```python
if series.df is None:
    print("No ECB deposit rate data available.")
else:
    result = calculate_daily_interest(
        principal=67_500.0,
        data=series.df,
        start_date="2022-08-06",
        end_date="2027-04-19",
        withdrawal_amount=1250.0,
    )

    print_month_starts(result)
    print_period_summary(result)
```

See `examples/example_ecb_rate_monthly_withdrawals.py` for a complete runnable script.

### Transaction account with dated balance changes

This scenario starts with an opening balance, has no recurring monthly withdrawal, and applies one-off deposits and withdrawals on specific dates. Each day's interest is calculated after that day's balance change:

```python
if series.df is None:
    print("No ECB deposit rate data available.")
else:
    result = calculate_daily_interest(
        principal=3_712.02,
        data=series.df,
        start_date="2026-01-01",
        end_date="2026-12-19",
        withdrawal_amount=0.0,
        balance_changes=[
            ("2026-04-03", -8.61),  # withdrawal
            ("2026-06-04", -283.54),  # withdrawal
            ("2026-06-15", 557.07),  # deposit
        ],
    )

    print_month_starts(result)
    print_period_summary(result)
```

See `examples/example_ecb_rate_transaction_account.py` for a complete runnable script.

## Frequency Parameter

Several functions such as `print_asset_stats()` and `plot_asset_stats()` accept a `frequency` parameter to control the resampling interval used for return and risk calculations.

### Supported Frequency Options

| Value  | Description | Meaning                               |
| ------ | ----------- | ------------------------------------- |
| `"D"`  | Daily       | Uses daily data without resampling    |
| `"ME"` | Month End   | Resamples data to month-end frequency |
| `"YE"` | Year End    | Resamples data to year-end frequency  |

### Example

```python
sp500.print_asset_stats(
    start_date="2015-01-01",
    end_date="2024-01-01",
    frequency="ME",  # Monthly statistics
)
```

---

## Generated Plots

The visualization includes the following panels. Plots can be displayed or saved to disk:
1. Price (optional log-scale)
2. Cumulative return
3. Drawdown
4. Rolling volatility
5. Rolling Sharpe ratio

---

## Project Structure

```text
marketecbanalysis/
│
├── .gitignore
├── .github/
│   └── workflows/
│       ├── docs.yml
│       ├── pre-commit.yml
│       ├── release.yml
│       └── tests.yml
│
├── docs/
│   ├── apidocs/
│   │   └── index.rst
│   ├── conf.py
│   ├── functionality.md
│   └── index.md
│
├── examples/
│   ├── example_ecb_rate_monthly_withdrawals.py
│   ├── example_ecb_rate_transaction_account.py
│   └── example_sp500_vs_bitcoin.py
│
├── src/
│   └── marketecbanalysis/
│       ├── __init__.py
│       ├── asset.py
│       ├── cachemanager.py
│       ├── cli.py
│       ├── config.py
│       ├── datafetcher.py
│       ├── deposit_rate.py
│       ├── py.typed
│       └── utils.py
│
├── tests/
│   ├── test_asset.py
│   ├── test_cachemanager.py
│   ├── test_cli.py
│   ├── test_datafetcher.py
│   ├── test_deposit_rate.py
│   ├── test_utils.py
│   └── test_version.py
│
├── CITATION.cff
├── LICENSE
├── README.md
└── pyproject.toml
```

---

## Documentation

**Online docs:** https://mzank.github.io/marketecbanalysis/

The project documentation is built using Sphinx and `autodoc2`.

### Local Build

To build the documentation locally, first install the documentation dependencies:

```bash
pip install -e .[docs]
```

Then run the Sphinx build:

```bash
sphinx-build -b html docs docs/_build/html
```

The generated HTML files will be available in the `docs/_build/html/` directory.

---

## Development

All development tools are configured within `pyproject.toml`. The project includes configuration for:
- black
- isort
- flake8 (via `flake8-pyproject`)
- pylint
- mypy
- pytest

### Git Hooks

The project uses `pre-commit` to ensure code quality. To install the hooks:

```bash
pip install -e .[dev]
pre-commit install
```

Once installed, the hooks will run automatically on every commit.

### Formatting

Run formatting manually:
```bash
black .
isort .
```

### Static Analysis

Run static checks manually:
```bash
flake8
pylint src/
mypy src/
```

To run all formatting, linting, and typing checks at once:
```bash
pre-commit run --all-files
```

### Testing

The project uses `pytest` for automated testing.

Run tests:
```bash
pytest
```

Run with coverage:
```bash
pytest --cov=marketecbanalysis --cov-report=term-missing
```

### Continuous Integration (CI)

On every push and pull request to the `main` branch, the following checks are performed automatically:
1. **Pre-commit:** All formatting, linting, and typing checks.
2. **Tests:** All unit tests are executed on Python 3.12.
3. **Docs:** The documentation is built and validated.

On pushes to `main`, the documentation is also automatically deployed to GitHub Pages.

### Releases

Pushing a tag in the form `vX.Y.Z` (for example, `v0.2.0`) triggers `.github/workflows/release.yml`. The workflow uses a concurrency group with `queue: max` (and `cancel-in-progress: false`) to process release runs sequentially.

Before publishing, it:
- verifies the tag is greater than the latest stable release on PyPI
- checks that `pyproject.toml` and `CITATION.cff` versions match the tag
- runs the version-consistency test (`tests/test_version.py`)
- builds source and wheel distributions
- validates distributions with `twine check dist/*`
- verifies downloaded artifacts include both a wheel (`*.whl`) and source distribution (`*.tar.gz`) before publish/release steps

It then publishes the distributions to PyPI with trusted publishing and creates or updates the GitHub Release for the tag.

---

## License

This project is licensed under the Apache License 2.0. See [LICENSE](LICENSE) for details.

You can also view the license here: https://www.apache.org/licenses/LICENSE-2.0

---
