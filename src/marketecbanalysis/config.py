"""
Configuration constants for the marketecbanalysis project.

This module centralizes cache settings, schema versioning,
parallelization parameters, and storage configuration.

Cache Settings:

| Setting          | Default Value     | Description                                           |
| ---------------- | ----------------- | ----------------------------------------------------- |
| CACHE_DIR        | "cache_history"   | Directory where cached data is stored.                |
| CACHE_MAX_AGE    | 1                 | Max lag/age in days before cached data is refreshed.  |
| SCHEMA_VERSION   | "1.0"             | Version of the cached data schema.                    |
| PARQUET_ENGINE   | "pyarrow"         | Engine used for storing Parquet files.                |
| MAX_WORKERS      | 6                 | Maximum number of parallel threads for fetching data. |

ECB Settings:

| Setting          | Default                                                                 |
| ---------------- | ----------------------------------------------------------------------- |
| DEPOSIT_RATE_URL | `https://data-api.ecb.europa.eu/service/data/FM/D.U2.EUR.4F.KR.DFR.LEV` |
| REQUEST_TIMEOUT  | 30.0                                                                    |
| ECB_CACHE_NAME   | "ecb_deposit_facility_rate"                                             |

`DEPOSIT_RATE_URL` is the ECB Data Portal series URL. `REQUEST_TIMEOUT` is
the HTTP timeout in seconds; `ECB_CACHE_NAME` is the cache key base.
"""

from typing import Literal

CACHE_DIR = "cache_history"
CACHE_MAX_AGE = 1
SCHEMA_VERSION = "1.0"
PARQUET_ENGINE: Literal["auto", "pyarrow", "fastparquet"] = "pyarrow"
MAX_WORKERS = 6

# ECB deposit facility rate settings
DEPOSIT_RATE_URL = (
    "https://data-api.ecb.europa.eu/service/data/FM/D.U2.EUR.4F.KR.DFR.LEV"
)
REQUEST_TIMEOUT = 30.0
ECB_CACHE_NAME = "ecb_deposit_facility_rate"
