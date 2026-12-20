import hashlib
import io
import json
from unittest.mock import MagicMock

import pytest

from crypto_research.pa import data
from tech_indicators.pa_crypto.config import BAR_MS
from .helpers import FIXTURES, cache_bars


def test_fixed_windows():
    manifest = json.loads((FIXTURES / "manifest.json").read_text())
    assert manifest["columns"] == ",".join(data.COLUMNS)
    for name, spec in manifest["samples"].items():
        raw = (FIXTURES / f"{name}.csv").read_bytes()
        assert hashlib.sha256(raw).hexdigest() == spec["sha256"]
        bars = cache_bars(name, tf=spec.get("timeframe", "4h"))
        assert len(bars) == spec["rows"]
        assert bars[0]["open_time"] == spec["open_time"]
        assert bars[-1]["close_time"] == spec["close_time"]
        assert all(b["open_time"] == a["close_time"] + 1 for a, b in zip(bars, bars[1:]))


def raw(i):
    return [i * BAR_MS, 3, 4, 1, 2, 0, (i + 1) * BAR_MS - 1]


def test_pagination_and_atomic_replace(monkeypatch):
    monkeypatch.setattr(data.time, "time", lambda: (1002 * BAR_MS + 500) / 1000)
    calls = []

    def fetch(params):
        calls.append(params)
        start = params["startTime"] // BAR_MS
        return [raw(i) for i in range(start, min(start + 1000, 1003))]

    monkeypatch.setattr(data, "request_page", fetch)
    bars, meta = data.load_closed(days=167)
    assert [p["startTime"] for p in calls] == [0, 1000 * BAR_MS]
    assert all(p["limit"] == 1000 and p["endTime"] == 1002 * BAR_MS + 499 for p in calls)
    assert len(bars) == meta["fetched_bars"] == 1002
    assert data.load_closed(days=167, offline=True)[0] == bars
    assert not list(data.DATA.glob("*.tmp"))


def test_mirror(monkeypatch):
    openers = [MagicMock(), MagicMock()]
    openers[0].open.side_effect = OSError
    openers[1].open.return_value = io.BytesIO(b"[]")
    build = MagicMock(side_effect=openers)
    monkeypatch.setattr(data.urllib.request, "build_opener", build)
    monkeypatch.setenv("PA_HTTP_PROXY", "http://localhost:7890")
    assert data.request_page({"limit": 1}) == []
    assert [call.args[0].proxies.get("https") for call in build.call_args_list] == [
        "http://localhost:7890", None]
    for opener, base in zip(openers, (data.BASE, data.FALLBACK)):
        assert opener.open.call_args.args[0].full_url == base + "?limit=1"


def test_outage(monkeypatch, cached):
    def fail(params):
        raise RuntimeError("断网")

    monkeypatch.setattr(data, "request_page", fail)
    bars, meta = data.load_closed(days=1)
    assert bars == cache_bars("btc") and meta["warnings"]
    with pytest.raises(RuntimeError, match="无可用现货"):
        data.load_closed("ETHUSDT")
    with pytest.raises(RuntimeError, match="离线模式"):
        data.load_closed("ETHUSDT", offline=True)


def test_gap_and_incremental_fill(monkeypatch, cached):
    path = data.DATA / "BTCUSDT_4h.csv"
    lines = path.read_text().splitlines()
    path.write_text("\n".join(lines[:2] + lines[3:]))
    with pytest.raises(ValueError, match="缺口"):
        data.load_closed(offline=True)
    path.write_text("\n".join(lines[:1] + lines[2:6]))
    first = int(lines[1].split(",")[0]) // BAR_MS
    monkeypatch.setattr(data.time, "time", lambda: (first + 6) * BAR_MS / 1000)
    starts = []

    def page(params):
        i = params["startTime"] // BAR_MS
        starts.append(i)
        return [raw(i), raw(i)]

    monkeypatch.setattr(data, "request_page", page)
    bars, meta = data.load_closed(days=1)
    assert starts == [first + 5, first]
    assert len(bars) == 6 and meta["fetched_bars"] == 2


@pytest.mark.parametrize("field,value", [("open", 0), ("low", float("nan")), ("high", 1),
                                         ("close_time", 10), ("open_time", 1)])
def test_invalid_bar(field, value):
    with pytest.raises(ValueError):
        data.normalize(dict(cache_bars("btc")[0], **{field: value}), 1800000000000)
