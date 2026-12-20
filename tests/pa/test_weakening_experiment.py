import hashlib
import json
import sys

import pytest

from crypto_research.pa import diagnosis
from crypto_research.pa.experiments import weakening_experiment as experiment
from .helpers import cache_bars


# 5633c18 原实验，单币 310 根，索引 300 切分。阈值、政策、检测器和评估均未替换。
EXPECTED = {
    "experiment_btc.json": "384cf80063e503a06125eb2cc18c0612366a63168b025533ac2df39210155e16",
    "isolation_btc.json": "80319877988d617f715e99c4fbc408105583f9a253c8dcb139d1f1f4417525e9",
    "manifest.json": "3f4c2d53bad86d827fbc24ed88fc938da2d54352b52cc96dd4c21a31f185581f",
    "sensitivity_btc.json": "82523737d5b559a60cf0261058d447c27d7e1b366e039a615628b3c2ff5b21d8",
    "signals_g2_btc.json": "70ac5d5834cb9a8050f2f705b9c2bd10c20fc959271bd102849cbac370b76a58",
}


def test_experiment_from_g0(research_output, monkeypatch):
    bars = cache_bars("btc")[:310]
    doc, _ = diagnosis.replay(bars, "BTCUSDT", weakening=False)
    source = research_output / "diagnosis/flags_btc.json"
    diagnosis.dump(source, doc)
    before = source.read_bytes()
    monkeypatch.setattr(sys, "argv", ["weakening_experiment"])
    with pytest.raises(ValueError, match="完整年度"):
        experiment.main()
    monkeypatch.setattr(experiment, "COINS", ("btc",))
    monkeypatch.setattr(experiment, "YEAR_BARS", len(bars))
    monkeypatch.setattr(experiment, "cut_time", lambda start: bars[300]["open_time"])
    experiment.main()
    assert before == source.read_bytes()
    output = research_output / "weakening"
    manifest = json.loads((output / "manifest.json").read_text())
    assert manifest["training_age_count"] == 2 and manifest["T_age"] == 23
    assert manifest["K_deep"] == 1.25
    assert {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in output.glob("*.json")} == EXPECTED
    report = (research_output / "reports/backtest-report-v0.2.md").read_text()
    assert "in-sample" in report and "同一回调可能同时产生" in report
    tables = [line for line in report.splitlines() if line.startswith("|")]
    assert hashlib.sha256(json.dumps(tables, ensure_ascii=False).encode()).hexdigest() == (
        "4ad24355ae804b84badf265cdbba8ae1d936930ee32e7738dc11b3d5c9562149")


def test_reject_filtered_baseline(research_output, monkeypatch):
    bars = cache_bars("btc")[:310]
    doc, _ = diagnosis.replay(bars, "BTCUSDT")
    diagnosis.dump(research_output / "diagnosis/flags_btc.json", doc)
    monkeypatch.setattr(experiment, "YEAR_BARS", len(bars))
    with pytest.raises(ValueError, match="G0"):
        experiment.experiment()
    assert not (research_output / "weakening/manifest.json").exists()
