from io import BytesIO, StringIO, TextIOWrapper
import re
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest
from rich.console import Console
from typer.testing import CliRunner

import StockIntelligence.cli as cli
import StockIntelligence.get_stock_data as stock_data


runner = CliRunner()


@pytest.fixture
def mock_dataset(monkeypatch):
    """Install a dataset stub and return the constructor and dataset mocks."""
    def install(data=None, error=None):
        dataset = Mock()
        dataset.read_daily_data.return_value = data
        dataset.read_daily_data.side_effect = error
        constructor = Mock(return_value=dataset)
        monkeypatch.setattr(cli, "GetStockData", constructor)
        return constructor, dataset

    return install


def test_daily_uses_default_period_and_prints_data(mock_dataset):
    data = pd.DataFrame({"Ticker": ["MSFT"], "Close": [100.5], "RSI": [None]})
    get_stock_data, dataset = mock_dataset(data)

    result = runner.invoke(cli.app, ["daily", "MSFT"])

    assert result.exit_code == 0
    for value in ("Ticker", "MSFT", "100.50", "—", "5d"):
        assert value in result.stdout
    get_stock_data.assert_called_once_with(name="MSFT", load_period="5d")
    dataset.read_daily_data.assert_called_once_with()


def test_daily_accepts_custom_period(mock_dataset):
    get_stock_data, dataset = mock_dataset(pd.DataFrame({"Close": [123.0]}))

    result = runner.invoke(cli.app, ["daily", "AAPL", "--period", "1mo"])

    assert result.exit_code == 0
    get_stock_data.assert_called_once_with(name="AAPL", load_period="1mo")
    dataset.read_daily_data.assert_called_once_with()


def test_wide_table_preserves_all_rows_and_columns(monkeypatch, mock_dataset):
    monkeypatch.setenv("COLUMNS", "35")
    data = pd.DataFrame({
        "First column": [11.234, 21.987],
        "Second column": [31, 41],
        "Third column": ["[bold]one[/bold]", "two"],
    })
    mock_dataset(data)

    result = runner.invoke(cli.app, ["daily", "MSFT", "--period", "1mo"])

    assert result.exit_code == 0
    for value in ("First column", "Second column", "Third column", "11.23",
                  "21.99", "31.00", "41.00", "[bold]one[/bold]", "two"):
        assert value in result.stdout
    assert "1mo" in result.stdout
    assert "(1/" in result.stdout


def test_empty_dataframe_is_reported(mock_dataset):
    mock_dataset(pd.DataFrame(columns=["Close"]))
    result = runner.invoke(cli.app, ["daily", "MSFT"])
    assert result.exit_code == 1
    assert "No data returned for MSFT" in result.stderr


def test_no_columns_can_be_displayed_directly(monkeypatch):
    output = StringIO()
    monkeypatch.setattr(cli, "Console", lambda: Console(file=output, width=80))
    cli.print_daily_data(pd.DataFrame(), "MSFT", "5d")
    assert "No columns to display." in output.getvalue()


def test_non_utf8_output_uses_ascii_separator(monkeypatch):
    output = BytesIO()
    stream = TextIOWrapper(output, encoding="cp1252")
    console = Console(file=stream, width=80, force_terminal=False)
    monkeypatch.setattr(cli, "Console", lambda: console)

    cli.print_daily_data(pd.DataFrame({"RSI": [None]}), "MSFT", "5d")
    stream.flush()

    text = output.getvalue().decode("cp1252")
    assert "MSFT - 5d" in text
    assert "—" not in text
    assert "| - " in text


def test_realistic_cell_types(mock_dataset):
    mock_dataset(pd.DataFrame({"Date": [pd.Timestamp("2025-01-02")],
                               "Volume": np.array([15000000], dtype="int64"),
                               "RSI": [np.nan], "williams_r": [-42.125]}))
    result = runner.invoke(cli.app, ["daily", "MSFT"])
    assert result.exit_code == 0
    for value in ("2025-01-02 00:00:00", "15000000.00", "—", "-42.12"):
        assert value in result.stdout


def test_long_cell_on_narrow_terminal(monkeypatch, mock_dataset):
    monkeypatch.setenv("COLUMNS", "20")
    mock_dataset(pd.DataFrame({"Text": ["abcdefghijklmnopqrstuvwxyz"]}))
    result = runner.invoke(cli.app, ["daily", "MSFT"])
    assert result.exit_code == 0
    # Rich wraps the cell across lines; reconstruct its content without borders.
    assert "abcdefghijklmnopqrstuvwxyz" in "".join(
        line.strip().strip("│| ") for line in result.stdout.splitlines()
    )


def test_daily_reports_failure(mock_dataset):
    mock_dataset(error=RuntimeError("network unavailable"))
    result = runner.invoke(cli.app, ["daily", "MSFT"])
    assert result.exit_code == 1
    assert "network unavailable" in result.stderr


def test_daily_requires_ticker():
    result = runner.invoke(cli.app, ["daily"])
    assert result.exit_code != 0
    assert "ticker" in result.output.lower()


def test_daily_help():
    result = runner.invoke(cli.app, ["daily", "--help"])
    assert result.exit_code == 0
    assert "--period" in result.stdout


def test_root_help_and_no_command():
    help_result = runner.invoke(cli.app, ["--help"])
    assert help_result.exit_code == 0
    assert "daily" in help_result.stdout
    no_args = runner.invoke(cli.app, [])
    assert no_args.exit_code != 0
    assert "Usage" in no_args.output


@pytest.mark.parametrize("ticker", ["msft", "BRK-B", "SAP.DE"])
def test_ticker_passes_through_unchanged(mock_dataset, ticker):
    constructor, _ = mock_dataset(pd.DataFrame({"Close": [1.0]}))
    result = runner.invoke(cli.app, ["daily", ticker])
    assert result.exit_code == 0
    constructor.assert_called_once_with(name=ticker, load_period="5d")


@pytest.mark.parametrize("ticker", ["", "   "])
def test_empty_ticker_is_rejected(mock_dataset, ticker):
    constructor, _ = mock_dataset()
    result = runner.invoke(cli.app, ["daily", ticker])
    assert result.exit_code == 1
    assert "Ticker must not be empty" in result.stderr
    constructor.assert_not_called()


@pytest.mark.parametrize("period", ["invalid", "", "0d", "-1mo"])
def test_invalid_period_is_rejected(mock_dataset, period):
    constructor, _ = mock_dataset()
    result = runner.invoke(cli.app, ["daily", "MSFT", "--period", period])
    assert result.exit_code == 1
    assert "Invalid period" in result.stderr
    constructor.assert_not_called()


@pytest.mark.parametrize("period", ["5d", "2wk", "1mo", "1y", "ytd", "max"])
def test_valid_periods_are_forwarded(mock_dataset, period):
    constructor, _ = mock_dataset(pd.DataFrame({"Close": [1.0]}))
    result = runner.invoke(cli.app, ["daily", "MSFT", "--period", period])
    assert result.exit_code == 0
    constructor.assert_called_once_with(name="MSFT", load_period=period)


@pytest.mark.parametrize("args, period", [([], "5d"), (["--period", "3mo"], "3mo")])
def test_daily_with_live_yahoo_data(args, period):
    """Exercise the CLI, real read_daily_data, and Yahoo Finance without mocks."""
    result = runner.invoke(cli.app, ["daily", "MSFT", *args])

    assert result.exit_code == 0, result.output
    for value in ("MSFT", period, "Date", "Close", "Volume", "Ticker",
                  "mavg_7_day", "rsi_14", "williams_r"):
        assert value in result.stdout
    assert re.search(r"\d{4}-\d{2}-\d{2}", result.stdout)
    assert re.search(r"\b\d+\.\d{2}\b", result.stdout)


def test_invalid_ticker_with_live_yahoo_data():
    """An unavailable ticker should produce an error, not an empty table."""
    ticker = "ZZZZZZZZZZZZZZZZZZZZINVALID"
    result = runner.invoke(cli.app, ["daily", ticker, "--period", "3mo"])

    assert result.exit_code == 1
    assert f"No data returned for {ticker}" in result.stderr


@pytest.mark.parametrize("frame", [
    pd.DataFrame(columns=pd.MultiIndex.from_product([["Close", "High", "Low", "Open", "Volume"], ["INVALID"]])),
    pd.DataFrame(),
],
                         ids=["empty-multiindex", "empty-plain"])
def test_empty_download_is_a_clear_error(monkeypatch, frame):
    download = Mock(return_value=frame)
    monkeypatch.setattr(stock_data.yf, "download", download)
    result = runner.invoke(cli.app, ["daily", "INVALID"])
    assert result.exit_code == 1
    assert "No data returned for INVALID" in result.stderr
    assert "Check the ticker and period" in result.stderr
    assert "Too many levels" not in result.stderr
    download.assert_called_once_with("INVALID", period="5d", progress=False)


def test_download_exception_is_reported(monkeypatch):
    monkeypatch.setattr(stock_data.yf, "download", Mock(side_effect=RuntimeError("network unavailable")))
    result = runner.invoke(cli.app, ["daily", "MSFT"])
    assert result.exit_code == 1
    assert "network unavailable" in result.stderr
