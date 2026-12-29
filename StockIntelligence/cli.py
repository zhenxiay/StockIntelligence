"""Command-line interface for retrieving daily stock data."""

import re
from numbers import Integral, Real

import pandas as pd
import typer
from pandas.api.types import is_numeric_dtype
from rich.cells import cell_len
from rich.console import Console
from rich.table import Table
from rich.text import Text

from StockIntelligence.get_stock_data import GetStockData

app = typer.Typer(help="Retrieve stock data.")


@app.callback()
def main():
    """StockIntelligence command-line interface."""


def _format_cell(value, missing):
    """Format scalar data without interpreting it as Rich markup."""
    if pd.isna(value):
        return missing
    if isinstance(value, Integral) and not isinstance(value, bool):
        return f"{value}.00"
    if isinstance(value, Real) and not isinstance(value, bool):
        return f"{value:.2f}"
    return str(value)


def print_daily_data(data, ticker, period):
    """Print every column, splitting wide tables into readable sections."""
    console = Console()
    # Redirected Windows output may be decoded as UTF-8 by another process.
    separator = "—" if console.encoding.lower().replace("-", "") == "utf8" else "-"
    headers = [str(column) for column in data.columns]
    rows = [[_format_cell(value, separator) for value in row]
            for row in data.itertuples(index=False, name=None)]
    if not headers:
        console.print(Text(f"{ticker} {separator} {period}: No columns to display."))
        return

    widths = [max([cell_len(header)] + [cell_len(row[i]) for row in rows])
              for i, header in enumerate(headers)]
    groups = []
    start = 0
    used = 1  # left table border
    for i, width in enumerate(widths):
        if i > start and used + width + 3 > console.width:
            groups.append((start, i))
            start, used = i, 1
        used += width + 3  # cell padding and right border
    groups.append((start, len(headers)))

    for group_number, (start, end) in enumerate(groups, 1):
        title = f"{ticker} {separator} {period}"
        if len(groups) > 1:
            title += f" ({group_number}/{len(groups)})"
        table = Table(
            title=Text(title, style="bold cyan"),
            header_style="bold magenta",
            min_width=min(console.width, cell_len(title) + 4),
        )
        for i in range(start, end):
            justify = "right" if is_numeric_dtype(data.dtypes.iloc[i]) else "left"
            table.add_column(Text(headers[i]), justify=justify, overflow="fold")
        for row in rows:
            table.add_row(*(Text(value) for value in row[start:end]))
        console.print(table)


@app.command()
def daily(
    ticker: str = typer.Argument(..., help="Yahoo Finance ticker symbol."),
    period: str = typer.Option("5d", "--period", help="Yahoo Finance history period."),
):
    """Fetch daily stock data and technical indicators."""
    if not ticker.strip():
        typer.echo("Ticker must not be empty.", err=True)
        raise typer.Exit(code=1)
    if period not in ("ytd", "max") and not re.fullmatch(r"[1-9]\d*(?:d|wk|mo|y)", period):
        typer.echo("Invalid period. Use e.g. 5d, 1mo, 1y, ytd or max.", err=True)
        raise typer.Exit(code=1)
    try:
        data = GetStockData(name=ticker, load_period=period).read_daily_data()
        if data.empty:
            raise ValueError(f"No data returned for {ticker}. Check the ticker and period.")
    except Exception as exc:
        typer.echo(f"Could not retrieve daily data: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    print_daily_data(data, ticker, period)


if __name__ == "__main__":
    app()
