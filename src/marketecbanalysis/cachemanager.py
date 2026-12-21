"""
Caching utilities for storing and retrieving historical market data.

This module defines the CacheManager class, which stores price data
locally in Parquet format and validates cache freshness and schema
versioning.

Configuration constants are imported from ``marketecbanalysis.config`` when
this module is loaded; changing them afterwards does not affect an already
imported CacheManager.
"""

import os
import time

import pandas as pd

from .config import CACHE_DIR, CACHE_MAX_AGE, PARQUET_ENGINE, SCHEMA_VERSION


class CacheManager:
    """
    Manage local caching of historical price data.

    The CacheManager handles reading, writing, validating freshness,
    and maintaining schema version compatibility for cached datasets.

    Notes
    -----
    ``cache_dir`` and ``schema_version`` are per-instance settings.
    ``CACHE_MAX_AGE`` and ``PARQUET_ENGINE`` are imported from
    ``marketecbanalysis.config`` when this module is loaded, so later
    changes to that module are not reflected in an existing instance.
    """

    def __init__(
        self, cache_dir: str = CACHE_DIR, schema_version: str = SCHEMA_VERSION
    ) -> None:
        """
        Initialize the CacheManager.

        Parameters
        ----------
        cache_dir : str
            Directory where cached files are stored.
        schema_version : str
            Version string used to validate cached file compatibility.

        Notes
        -----
        Only cache location and schema version are configured per instance.
        Freshness thresholds and the parquet engine come from
        ``marketecbanalysis.config`` at module import time, not dynamically
        at each call.
        """

        self.cache_dir = cache_dir
        self.schema_version = schema_version
        os.makedirs(self.cache_dir, exist_ok=True)

    def get_cache_path(self, name: str) -> str:
        """
        Return the full cache file path for a cache entry.

        Parameters
        ----------
        name : str
            Cache key (e.g. a ticker symbol or dataset name).

        Returns
        -------
        str
            Absolute path to the corresponding Parquet file.
        """

        return os.path.join(self.cache_dir, f"{name}.parquet")

    def is_price_data_fresh(self, df: pd.DataFrame) -> bool:
        """
        Determine whether cached price data is current by observation date.

        Freshness is determined by comparing the most recent date
        in the dataset to the latest business day. The allowed lag is the
        ``CACHE_MAX_AGE`` value imported from ``marketecbanalysis.config``
        when this module was loaded. Use this for market price series; for
        file-age freshness use :meth:`is_cache_file_fresh`.

        Parameters
        ----------
        df : pandas.DataFrame
            Cached price data indexed by date.

        Returns
        -------
        bool
            True if the data is considered fresh, otherwise False.
        """

        if df.empty:
            return False

        youngest_date = df.index.max().normalize()
        ref_day = pd.offsets.BDay().rollback(pd.Timestamp.now().normalize())

        age = (ref_day - youngest_date).days
        return age <= CACHE_MAX_AGE

    def is_cache_file_fresh(self, name: str, max_age_days: int = CACHE_MAX_AGE) -> bool:
        """
        Determine whether a cache file is recent enough by modification time.

        This is a generic file-age freshness check for cached datasets that do
        not use the price-series business-day freshness policy. The default
        ``max_age_days`` is the ``CACHE_MAX_AGE`` value imported from
        ``marketecbanalysis.config`` at module import time. Use
        :meth:`is_price_data_fresh` for market price observations.

        Parameters
        ----------
        name : str
            Cache key (e.g. a ticker symbol or dataset name).
        max_age_days : int, default CACHE_MAX_AGE (value at import time)
            Maximum allowed age of the cache file in days.

        Returns
        -------
        bool
            True if the cache file exists and is within the age limit.
        """

        path = self.get_cache_path(name)
        if not os.path.exists(path):
            return False

        age_days = (time.time() - os.path.getmtime(path)) / 86400
        return age_days <= max_age_days

    def load(self, name: str) -> pd.DataFrame | None:
        """
        Load cached data for a cache entry if available and valid.

        A cache entry is considered valid if the file exists, can be read,
        and matches the expected schema version.

        Parameters
        ----------
        name : str
            Cache key (e.g. a ticker symbol or dataset name).

        Returns
        -------
        pandas.DataFrame | None
            Cached data if valid, otherwise None.
        """

        path = self.get_cache_path(name)
        if os.path.exists(path):
            try:
                df = pd.read_parquet(path, engine=PARQUET_ENGINE)
                if df.attrs.get("schema_version") == self.schema_version:
                    return df
            except Exception:
                print(f"Cache corrupted for {name}, refetching.")
        return None

    def save(self, df: pd.DataFrame, name: str) -> None:
        """
        Save a DataFrame to the cache.

        The schema version is stored in the DataFrame metadata to ensure
        compatibility with future versions.

        Parameters
        ----------
        df : pandas.DataFrame
            Data to store.
        name : str
            Cache key (e.g. a ticker symbol or dataset name).

        Returns
        -------
        None
        """

        to_save = df.copy(deep=False)
        to_save.attrs = {**df.attrs, "schema_version": self.schema_version}
        path = self.get_cache_path(name)
        to_save.to_parquet(path, engine=PARQUET_ENGINE)
