import csv
from pathlib import Path

from crypto_research.pa.data import COLUMNS, normalize, timeframe_ms

FIXTURES = Path(__file__).parent / "fixtures"


def cache_bars(name, tf="4h"):
    bar_ms = timeframe_ms(tf)
    with (FIXTURES / f"{name}.csv").open() as stream:
        return [normalize(row, 1800000000000, bar_ms) for row in csv.DictReader(stream, fieldnames=COLUMNS)]
