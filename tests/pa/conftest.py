import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from types import SimpleNamespace

import pytest

from crypto_research.pa import data, live_scan, render_review, run
from tech_indicators.pa_crypto.retro import Engine
from tech_indicators.pa_crypto.signals import run_signals
from .helpers import FIXTURES, cache_bars


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("禁止网络或真实发送")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(live_scan, "subprocess", SimpleNamespace(run=forbidden))
    monkeypatch.setattr(data, "DATA", tmp_path / "data" / "pa")
    monkeypatch.setattr(data, "time", SimpleNamespace(time=lambda: 1800000000))
    for module in (live_scan, render_review, run):
        monkeypatch.setattr(module, "ROOT", tmp_path)
        monkeypatch.setattr(module, "OUT", tmp_path / "output" / "pa")


@pytest.fixture
def cached():
    data.DATA.mkdir(parents=True)
    for coin in ("btc", "ar"):
        path = data.DATA / f"{coin.upper()}USDT_4h.csv"
        path.write_text(",".join(data.COLUMNS) + "\n" + (FIXTURES / f"{coin}.csv").read_text())


@pytest.fixture
def frozen(cached, monkeypatch):
    for coin in ("BTC", "AR"):
        monkeypatch.setattr(sys, "argv", ["run", "--offline", "--symbol", coin + "USDT"])
        run.main()
    return run.OUT


@pytest.fixture(scope="session")
def review_root(tmp_path_factory):
    root = tmp_path_factory.mktemp("review")
    out = root / "output" / "pa"
    inputs = out / "diagnosis3y"
    inputs.mkdir(parents=True)
    bars = cache_bars("btc_review")
    # 时态交互集中在 465–529，完整三年仅需要行情、旗子与密度。
    engine, state, signals = run_signals(bars[:540], shallow=True)
    engine.replay(bars[540:])
    doc = dict(symbol="BTCUSDT", bars=bars, flags=engine.flags, states=state.states,
               states_reviewed=state.states_reviewed, state_observations=state.observations,
               candidate_resolutions=state.candidate_resolutions, realtime=state.realtime,
               notices=state.notices, opportunities=signals.opportunities)
    (inputs / "flags_btc.json").write_text(json.dumps(doc, ensure_ascii=False))
    old = Engine().replay(bars).flags
    rescue = next(c for c in engine.changes if c["trigger_index"] == 494)
    summary = {"before": {"flags": 36}, "btc_anchor": [old[-1], *rescue["after"]]}
    (inputs / "flags_v03_summary_btc.json").write_text(json.dumps(summary))
    comparison = out / "flags_v03"
    comparison.mkdir()
    (comparison / "review_v3_old_btc.json").write_text(json.dumps({"flags": old}))
    # 其余币仅检查切换与顺序，ETH 和 BNB 使用合成短序列。
    for coin in ("eth", "sol", "bnb", "ar"):
        sample = cache_bars(coin) if coin in ("sol", "ar") else bars[:24]
        other = dict(symbol=coin.upper() + "USDT", bars=sample, flags=[])
        (inputs / f"flags_{coin}.json").write_text(json.dumps(other))
    return root


@pytest.fixture(scope="session")
def review_pages(review_root):
    out = review_root / "output" / "pa"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(render_review, "ROOT", review_root)
        patch.setattr(render_review, "OUT", out)
        for args in ([], ["--fixture", "--single"]):
            patch.setattr(sys, "argv", ["render_review", *args])
            render_review.main()
    return out / "flags_v03"


@pytest.fixture(scope="session")
def node():
    return shutil.which("node") or pytest.skip("需要 Node 执行页面脚本")


@pytest.fixture(scope="session")
def js_cases(node, review_pages):
    results = {}
    for kind, suffix in (("canvas", ""), ("temporal", "_fixture")):
        driver = Path(__file__).with_name(f"review_{kind}_harness.js")
        page = review_pages / f"review_v3_btc{suffix}.html"
        result = subprocess.run([node, driver, page], capture_output=True, text=True, timeout=90)
        assert result.stdout, result.stderr
        results.update(json.loads(result.stdout)["cases"])
    return results


@pytest.fixture
def research_output(tmp_path, monkeypatch):
    from crypto_research.pa import backtest, diagnosis
    from crypto_research.pa.experiments import weakening_experiment

    for module in (diagnosis, weakening_experiment):
        monkeypatch.setattr(module, "ROOT", tmp_path)
    for module in (diagnosis, weakening_experiment, backtest):
        monkeypatch.setattr(module, "OUT", run.OUT)
    monkeypatch.setattr(diagnosis, "DATA", data.DATA)
    return run.OUT
