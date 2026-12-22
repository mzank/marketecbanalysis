"""
Tests for the marketecbanalysis CLI module.

This module verifies that the command-line interface correctly parses
arguments, initializes the DataFetcher, loads assets, and invokes
the expected asset methods with proper parameters. External
dependencies are mocked to avoid network access and filesystem I/O.
"""

import sys
from unittest.mock import MagicMock

import pandas as pd
import pytest

from marketecbanalysis import __version__, cli, deposit_rate


@pytest.fixture
def mock_datafetcher(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[MagicMock, MagicMock, MagicMock]:
    """
    Provide a mocked DataFetcher and asset instance.

    Returns
    -------
    tuple
        Mocked DataFetcher class, instance, and asset object.
    """

    # Create mock asset
    mock_asset = MagicMock()
    mock_asset.label = "TEST"

    # Load_assets returns dict of assets
    mock_fetcher_instance = MagicMock()
    mock_fetcher_instance.load_assets.return_value = {"TEST": mock_asset}

    mock_fetcher_class = MagicMock(return_value=mock_fetcher_instance)

    # Patch DataFetcher in cli module
    monkeypatch.setattr(cli, "DataFetcher", mock_fetcher_class)

    return mock_fetcher_class, mock_fetcher_instance, mock_asset


def test_cli_execution_with_required_arguments(
    monkeypatch: pytest.MonkeyPatch,
    mock_datafetcher: tuple[MagicMock, MagicMock, MagicMock],
) -> None:
    """
    Verify CLI execution with required arguments.

    Ensures DataFetcher is initialized correctly and asset methods
    are called with expected parameters.
    """

    mock_fetcher_class, mock_fetcher_instance, mock_asset = mock_datafetcher

    test_args = [
        "marketecbanalysis",
        "--tickers",
        "TEST",
        "--start",
        "2020-01-01",
        "--end",
        "2021-01-01",
    ]

    monkeypatch.setattr(sys, "argv", test_args)

    cli.main()

    # Verify DataFetcher initialized correctly
    mock_fetcher_class.assert_called_once_with({"TEST": {"label": "TEST"}})

    # Verify assets loaded
    mock_fetcher_instance.load_assets.assert_called_once()

    # Verify stats printed correctly
    mock_asset.print_asset_stats.assert_called_once_with(
        "2020-01-01",
        "2021-01-01",
        frequency="D",
    )

    # Verify plotting called correctly
    mock_asset.plot_asset_stats.assert_called_once_with(
        start_date="2020-01-01",
        end_date="2021-01-01",
        frequency="D",
        log_price=True,
        sharpe_window=126,
        risk_free_rate=0.02,
        save_path="Stats_TEST.pdf",
    )


def test_cli_version_prints_version_and_skips_data_loading(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    mock_datafetcher: tuple[MagicMock, MagicMock, MagicMock],
) -> None:
    """--version prints the installed version without requiring other options."""

    monkeypatch.setattr(sys, "argv", ["marketecbanalysis", "--version"])

    with pytest.raises(SystemExit) as exc_info:
        cli.main()

    assert exc_info.value.code == 0
    assert capsys.readouterr().out == f"marketecbanalysis {__version__}\n"
    mock_datafetcher[0].assert_not_called()


def test_cli_default_end_date(
    monkeypatch: pytest.MonkeyPatch,
    mock_datafetcher: tuple[MagicMock, MagicMock, MagicMock],
) -> None:
    """
    Verify CLI uses default end date when not explicitly provided.
    """

    mock_fetcher_class, mock_fetcher_instance, mock_asset = mock_datafetcher

    test_args = [
        "marketecbanalysis",
        "--tickers",
        "TEST",
        "--start",
        "2020-01-01",
    ]

    monkeypatch.setattr(sys, "argv", test_args)

    cli.main()

    # Ensure print called once
    assert mock_asset.print_asset_stats.call_count == 1

    # Extract actual end date passed
    _, kwargs = mock_asset.plot_asset_stats.call_args

    assert kwargs["start_date"] == "2020-01-01"
    assert "end_date" in kwargs
    assert kwargs["log_price"] is True
    assert kwargs["sharpe_window"] == 126
    assert kwargs["risk_free_rate"] == 0.02


def test_cli_requires_tickers(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Verify CLI exits when required arguments are missing.
    """

    test_args = [
        "marketecbanalysis",
        "--start",
        "2020-01-01",
    ]

    monkeypatch.setattr(sys, "argv", test_args)

    with pytest.raises(SystemExit):
        cli.main()


def _interest_result_df() -> pd.DataFrame:

    index = pd.to_datetime(
        [
            "2024-01-01",
            "2024-01-15",
            "2024-02-01",
            "2024-07-01",
            "2024-07-10",
        ]
    )
    return pd.DataFrame(
        {
            "rate": [4.0, 4.0, 3.5, 3.0, 3.0],
            "daily_interest": [0.1] * 5,
            "tax": [0.0, 0.0, 1.0, 2.0, 0.0],
            "withdrawal": [0.0] * 5,
            "deposit": [0.0] * 5,
            "balance_change": [0.0] * 5,
            "balance": [1000.0, 1001.5, 1100.0, 1200.0, 1201.0],
            "cumulative_interest": [1.0, 2.0, 10.0, 20.0, 21.0],
            "cumulative_tax": [0.0, 0.0, 2.5, 5.0, 5.0],
            "cumulative_withdrawals": [0.0, 0.0, 100.0, 200.0, 200.0],
            "cumulative_deposits": [0.0] * 5,
            "net_interest": [1.0, 2.0, 7.5, 15.0, 16.0],
        },
        index=index,
    )


def test_print_month_starts_prints_first_day_rows(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Only first-of-month rows are printed in the month-start report."""
    deposit_rate.print_month_starts(_interest_result_df())

    out = capsys.readouterr().out
    assert "State on the first day of each month" in out
    assert "01.01.2024" in out
    assert "01.02.2024" in out
    assert "01.07.2024" in out
    assert "15.01.2024" not in out
    assert "10.07.2024" not in out
    assert "1,100.00" in out

    lines = out.splitlines()
    title_index = lines.index("State on the first day of each month")
    note_index = lines.index(
        "'Net int. added', 'Deposits (prev)', and 'Withdrawals (prev)' are "
        "values based on the previous month, i.e., 1 month only."
    )
    header_index = next(i for i, line in enumerate(lines) if line.startswith("Date"))
    assert title_index < note_index < header_index

    header = lines[header_index]
    expected_headers = [
        "Date",
        "Balance",
        "Rate %",
        "Net int. added",
        "Int. cum.",
        "Tax cum.",
        "Deposits (prev)",
        "Withdrawals (prev)",
        "Dep. cum. (monthly)",
        "Wd. cum. (monthly)",
    ]
    positions = [header.index(column) for column in expected_headers]
    assert positions == sorted(positions)

    february = next(line for line in out.splitlines() if line.startswith("01.02.2024"))
    expected_values = [
        f"{1100.0:>15,.2f}",
        f"{3.5:>8.2f}",
        f"{1.0:>16,.2f}",
        f"{10.0:>15,.2f}",
        f"{2.5:>12,.2f}",
        f"{0.0:>17,.2f}",
        f"{0.0:>20,.2f}",
        f"{0.0:>20,.2f}",
        f"{100.0:>20,.2f}",
    ]
    value_positions = []
    offset = 0
    for value in expected_values:
        position = february.index(value, offset)
        value_positions.append(position)
        offset = position + len(value)
    assert value_positions == sorted(value_positions)


def test_print_month_starts_handles_empty(capsys: pytest.CaptureFixture[str]) -> None:
    """Empty month-start input prints a friendly message."""

    deposit_rate.print_month_starts(pd.DataFrame())

    out = capsys.readouterr().out
    assert "No data in the period." in out


def test_print_month_starts_handles_no_month_start_rows(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Periods without a month-start day print a specific message."""
    df = _interest_result_df().loc[["2024-01-15", "2024-07-10"]]
    deposit_rate.print_month_starts(df)

    out = capsys.readouterr().out
    assert "No first days of a month in the period." in out


def test_print_period_summary_prints_start_jan_jul_end_without_duplicates(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Summary includes start/end and Jan/Jul boundaries without duplicates."""
    deposit_rate.print_period_summary(_interest_result_df())

    out = capsys.readouterr().out
    assert "State at start/end and on 1 January / 1 July" in out

    lines = out.splitlines()
    title_index = lines.index("State at start/end and on 1 January / 1 July")
    note_index = lines.index(
        "'Net int. added', 'Deposits (prev)', and 'Withdrawals (prev)' are "
        "values based on the previous month, i.e., 1 month only."
    )
    header_index = next(i for i, line in enumerate(lines) if line.startswith("Date"))
    assert title_index < note_index < header_index

    # Start is also Jan 1, so it must not be duplicated.
    assert out.count("01.01.2024") == 1
    assert out.count("01.07.2024") == 1
    assert "10.07.2024" in out
    assert "15.01.2024" not in out
    assert "01.02.2024" not in out


def test_print_period_summary_handles_empty(capsys: pytest.CaptureFixture[str]) -> None:
    """Empty summary input prints a friendly message."""

    deposit_rate.print_period_summary(pd.DataFrame())

    out = capsys.readouterr().out
    assert "No data in the period." in out
