from io import BytesIO, TextIOWrapper
from unittest.mock import Mock

import pandas as pd
from typer.testing import CliRunner
from rich.console import Console

import StockIntelligence.cli as cli


runner = CliRunner()


def test_daily_uses_default_period_and_prints_data(monkeypatch):
    data = pd.DataFrame({"Ticker": ["MSFT"], "Close": [100.5], "RSI": [None]})
    dataset = Mock()
    dataset.read_daily_data.return_value = data
    get_stock_data = Mock(return_value=dataset)
    monkeypatch.setattr(cli, "GetStockData", get_stock_data)

    result = runner.invoke(cli.app, ["daily", "MSFT"])

    assert result.exit_code == 0
    assert "Ticker" in result.stdout
    assert "MSFT" in result.stdout
    assert "100.50" in result.stdout
    assert "—" in result.stdout
    assert "5d" in result.stdout
    get_stock_data.assert_called_once_with(name="MSFT", load_period="5d")
    dataset.read_daily_data.assert_called_once_with()


def test_daily_accepts_custom_period(monkeypatch):
    dataset = Mock()
    dataset.read_daily_data.return_value = pd.DataFrame({"Close": [123.0]})
    get_stock_data = Mock(return_value=dataset)
    monkeypatch.setattr(cli, "GetStockData", get_stock_data)

    result = runner.invoke(cli.app, ["daily", "AAPL", "--period", "1mo"])

    assert result.exit_code == 0
    get_stock_data.assert_called_once_with(name="AAPL", load_period="1mo")
    dataset.read_daily_data.assert_called_once_with()


def test_wide_table_preserves_all_rows_and_columns(monkeypatch):
    monkeypatch.setenv("COLUMNS", "35")
    data = pd.DataFrame({
        "First column": [11.234, 21.987],
        "Second column": [31, 41],
        "Third column": ["[bold]one[/bold]", "two"],
    })
    dataset = Mock()
    dataset.read_daily_data.return_value = data
    monkeypatch.setattr(cli, "GetStockData", Mock(return_value=dataset))

    result = runner.invoke(cli.app, ["daily", "MSFT", "--period", "1mo"])

    assert result.exit_code == 0
    for value in ("First column", "Second column", "Third column", "11.23",
                  "21.99", "31.00", "41.00", "[bold]one[/bold]", "two"):
        assert value in result.stdout
    assert "1mo" in result.stdout
    assert "(1/" in result.stdout


def test_empty_dataframe_is_displayed(monkeypatch):
    dataset = Mock()
    dataset.read_daily_data.return_value = pd.DataFrame(columns=["Close"])
    monkeypatch.setattr(cli, "GetStockData", Mock(return_value=dataset))

    result = runner.invoke(cli.app, ["daily", "MSFT"])

    assert result.exit_code == 0
    assert "Close" in result.stdout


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
    assert "-" in text


def test_daily_reports_failure(monkeypatch):
    dataset = Mock()
    dataset.read_daily_data.side_effect = RuntimeError("network unavailable")
    monkeypatch.setattr(cli, "GetStockData", Mock(return_value=dataset))

    result = runner.invoke(cli.app, ["daily", "MSFT"])

    assert result.exit_code == 1
    assert "network unavailable" in result.stderr


def test_daily_requires_ticker():
    result = runner.invoke(cli.app, ["daily"])
    assert result.exit_code != 0


def test_daily_help():
    result = runner.invoke(cli.app, ["daily", "--help"])
    assert result.exit_code == 0
    assert "--period" in result.stdout
