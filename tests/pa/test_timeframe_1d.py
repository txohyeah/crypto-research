import json
import sys

import pytest

from crypto_research.pa import data, live_scan, run
from .helpers import FIXTURES, cache_bars

DAY = 86_400_000


@pytest.fixture
def daily_cache():
    data.DATA.mkdir(parents=True)
    path = data.DATA / "BTCUSDT_1d.csv"
    path.write_text(",".join(data.COLUMNS) + "\n" + (FIXTURES / "btcusdt_1d.csv").read_text())
    return path


def test_daily_boundaries():
    row = dict(open_time=0, open=2, high=3, low=1, close=2)
    assert data.normalize(row, DAY, DAY)["close_time"] == DAY - 1
    assert data.normalize(row, DAY - 1, DAY) is None
    for invalid in (dict(row, open_time=DAY // 6), dict(row, close_time=DAY // 6 - 1)):
        with pytest.raises(ValueError, match="时间边界"):
            data.normalize(invalid, 2 * DAY, DAY)
    with pytest.raises(ValueError, match="周期"):
        data.load_closed(tf="1h", offline=True)


def test_daily_offline(daily_cache):
    bars, meta = data.load_closed(days=400, offline=True, tf="1d")
    assert bars == cache_bars("btcusdt_1d", tf="1d")[-400:]
    assert meta["cached_bars"] == 450
    lines = daily_cache.read_text().splitlines()
    daily_cache.write_text("\n".join(lines[:2] + lines[3:]))
    with pytest.raises(ValueError, match="缺口"):
        data.load_closed(days=400, offline=True, tf="1d")


def test_daily_pagination(monkeypatch):
    starts = []

    def fetch(params):
        assert params["interval"] == "1d"
        starts.append(params["startTime"])
        first = params["startTime"] // DAY
        return [[i * DAY, 2, 3, 1, 2, 0, (i + 1) * DAY - 1]
                for i in range(first, min(first + 1000, 1002))]

    monkeypatch.setattr(data.time, "time", lambda: 1001 * DAY / 1000)
    monkeypatch.setattr(data, "request_page", fetch)
    bars, _ = data.load_closed(days=1001, tf="1d")
    assert starts == [0, 1000 * DAY]
    assert len(bars) == 1001
    assert (data.DATA / "BTCUSDT_1d.csv").is_file()


@pytest.mark.parametrize("options,days,lookback", [
    ([], 400, 1),
    (["--days", "350", "--lookback", "0", "--json-out", "custom.json"], 350, 0),
])
def test_daily_scan(daily_cache, monkeypatch, capsys, options, days, lookback):
    monkeypatch.setattr(live_scan, "SYMBOLS", ("BTCUSDT",))
    monkeypatch.setattr(data.time, "time", lambda: 1797724800)
    monkeypatch.setattr(data, "request_page", lambda params: [])
    monkeypatch.setattr(sys, "argv", ["live_scan", "--tf", "1d", *options])
    live_scan.main()
    path = live_scan.ROOT / "custom.json" if options else live_scan.OUT / "live_scan/latest_1d.json"
    doc = json.loads(path.read_text())
    row, = doc["rows"]
    assert row["error"] is None
    assert doc["tf"] == "1d"
    assert doc["days"] == row["bars"] == days
    assert doc["lookback"] == lookback
    assert row["last_close_time_cst"] == "2026-12-20 08:00"
    assert doc["hit_count"] == 0
    assert row["new_opportunities"] == []
    assert row["macro"]["as_of_at"] == 1797724799999
    assert doc["text"].startswith("PA 策略 1d 08:00")
    assert capsys.readouterr().out.startswith(doc["text"])
    assert not (live_scan.OUT / "live_scan/latest.json").exists()


@pytest.mark.parametrize("options,days", [([], 400), (["--days", "350", "--output-dir", "custom"], 350)])
def test_daily_render(daily_cache, monkeypatch, options, days):
    monkeypatch.setattr(sys, "argv", ["run", "--tf", "1d", "--offline", *options])
    run.main()
    out = run.ROOT / "custom" if options else run.OUT / "1d"
    doc = json.loads((out / "flags_btcusdt.json").read_text())
    meta = doc["meta"]
    assert meta["interval"] == "1d"
    assert meta["market_label"] == "SPOT BTCUSDT 1d"
    assert meta["bars"] == days
    bars = cache_bars("btcusdt_1d", tf="1d")[-days:]
    preview = doc["macro_preview"]
    assert preview["as_of_at"] == bars[-1]["close_time"]
    for point in (doc["macro_fallback"], preview["question"]):
        assert point["anchor_pivot_at"] == bars[point["anchor_index"]]["close_time"]
        assert point["pivot_at"] == bars[point["index"]]["close_time"]
        assert point["shown_at"] == bars[point["shown_index"]]["close_time"]
    fallback = doc["macro_fallback"]
    assert fallback["micro_available_at"] == bars[fallback["micro_available_index"]]["close_time"]
    html = (out / "flags_btcusdt.html").read_text()
    assert "<title>SPOT BTCUSDT 1d · 旗子标注" in html
    assert "BTCUSDT 4h" not in html
