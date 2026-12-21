"""
marketecbanalysis

A Python toolkit for downloading, caching, and analyzing financial market data.

The package provides a simple interface to retrieve historical asset prices,
compute performance metrics (e.g. return, volatility, drawdown), and generate
visualizations for financial analysis.

Public API:
    - DataFetcher: Load and manage multiple financial assets
    - Asset: Analyze and visualize individual asset performance
    - CacheManager: Local Parquet-based cache for market and ECB data
    - DepositRateSeries: Load and cache ECB deposit facility rate data
    - calculate_daily_interest: Compound interest with monthly deposits and dated balance changes
    - print_period_summary: Print period summary for interest calculations
    - print_month_starts: Print month-start states for interest calculations
"""

from importlib.metadata import PackageNotFoundError, version

from .asset import Asset
from .cachemanager import CacheManager
from .datafetcher import DataFetcher
from .deposit_rate import (
    DepositRateSeries,
    calculate_daily_interest,
    print_month_starts,
    print_period_summary,
)

__all__ = [
    "DataFetcher",
    "Asset",
    "CacheManager",
    "DepositRateSeries",
    "calculate_daily_interest",
    "print_period_summary",
    "print_month_starts",
    "__version__",
]

try:
    # The version is defined once, in pyproject.toml.
    __version__ = version("marketecbanalysis")
except PackageNotFoundError:  # running from an uninstalled source checkout
    __version__ = "0.0.0"
