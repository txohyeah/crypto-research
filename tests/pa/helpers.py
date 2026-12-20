import csv
from pathlib import Path

from crypto_research.pa.data import COLUMNS, normalize

FIXTURES = Path(__file__).parent / "fixtures"


def cache_bars(name):
    with (FIXTURES / f"{name}.csv").open() as stream:
        return [normalize(row, 1800000000000) for row in csv.DictReader(stream, fieldnames=COLUMNS)]
