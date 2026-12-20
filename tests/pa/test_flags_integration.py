from tech_indicators.pa_crypto import config as cfg
from tech_indicators.pa_crypto.retro import Engine
from crypto_research.pa.data import normalize
from crypto_research.pa.render import render


def bar(i, close=100, span=0.25):
    """规则 0：构造仅供测试的确定性 4h K 线，不进入真实缓存。"""
    return {"open_time": i * cfg.BAR_MS, "close_time": (i + 1) * cfg.BAR_MS - 1,
            "open": close, "high": close + span, "low": close - span, "close": close}


def path(closes):
    """规则 0、7：预热后接合成收盘路径。"""
    return [bar(i, c) for i, c in enumerate([100] * cfg.ATR_PERIOD + closes)]


def test_unclosed_bar_excluded_and_render_offline():
    """规则 0、14：未收盘不入缓存，HTML 无外部脚本和请求。"""
    b = bar(100)
    assert normalize(b, b["close_time"]) is None
    assert normalize(b, b["close_time"] + 1) == b
    engine = Engine().replay(path([101, 105, 104, 100, 95, 96]))
    page = render(engine.bars, engine.flags,
                  {"market_label": "SPOT BTCUSDT 4h", "data_cutoff": b["close_time"], "warnings": []})
    assert "SPOT BTCUSDT 4h" in page and "<canvas" in page
    assert "<script src=" not in page and "fetch(" not in page and "https://" not in page
    assert "wheel" in page and "pointermove" in page
    assert len(page.encode()) < 5_000_000


def test_v02_offline_cache_unchanged_and_no_network(cached):
    """规则 15：离线验收不触网、不改缓存，固定 ATR 初始化起点。"""
    from unittest.mock import patch
    from crypto_research.pa import data
    cache = data.DATA / "BTCUSDT_4h.csv"
    before = cache.read_bytes()
    with patch.object(data, "request_page", side_effect=AssertionError("离线不应拉数")):
        bars, meta = data.load_closed(offline=True)
    assert cache.read_bytes() == before and len(bars) == 540
    assert meta["offline"] and meta["fetched_bars"] == 0


def test_offline_env_and_directory_limit(monkeypatch, cached, tmp_path):
    import sys
    import pytest
    from crypto_research.pa import run

    monkeypatch.setenv("PA_OFFLINE", "1")
    monkeypatch.setattr(sys, "argv", ["run", "--days", "20", "--output-dir", "../outside"])
    with pytest.raises(ValueError, match="产物目录必须在本库内"):
        run.main()
