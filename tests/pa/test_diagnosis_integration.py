import hashlib
import json
import sys
from unittest.mock import Mock

import pytest

from crypto_research.pa import data, diagnosis
from tech_indicators.pa_crypto.config import BAR_MS
from .helpers import cache_bars


def test_replay_diagnose_verdict():
    doc, trades = diagnosis.replay(cache_bars("btc")[:310], "BTCUSDT")
    stats = diagnosis.diagnose(doc, trades)
    samples = stats["age_samples"]
    verdict = diagnosis.verdict(samples, False)
    assert len(samples) == 3 and verdict["conclusion"] == "样本不足"
    evidence = [doc, trades, stats, verdict, diagnosis.profile_svg(samples)]
    # 原 5633c18 逐根诊断，含完整时态、交易、画像及 SVG。
    assert hashlib.sha256(json.dumps(evidence, ensure_ascii=False).encode()).hexdigest() == (
        "a901c8d82875ab6522407a65710f9951c7d3e2089977bb380fc46ed6ba2c4b8c")


def test_history_offline_gap_conflict_and_preservation(research_output, cached):
    path = data.DATA / "BTCUSDT_4h.csv"
    lines = path.read_text().splitlines()
    path.write_text("\n".join(lines[:3] + lines[5:7]))
    before = path.read_bytes()
    start = int(lines[1].split(",")[0])
    target = research_output / "diagnosis/data" / path.name
    target.parent.mkdir(parents=True)
    row = lines[1].split(",")
    row[4] = row[1]
    target.write_text("\n".join([lines[0], ",".join(row), lines[7]]))
    request = Mock()
    bars, meta = diagnosis.fetch_history("BTCUSDT", days=1, now_ms=start + 6 * BAR_MS,
                                          request=request)
    request.assert_not_called()
    assert path.read_bytes() == before and lines[7] in target.read_text()
    assert not meta["complete"] and meta["cached_bars"] == 4
    assert bars == cache_bars("btc")[4:6]
    assert meta["excluded_contiguous_runs"][0]["bars"] == 2
    assert meta["conflicts"][0]["new_source"] == "诊断缓存"
    assert meta["missing_ranges"] == [(start + 2 * BAR_MS, start + 4 * BAR_MS)]


def test_paging_retry_and_unclosed_bar(research_output):
    calls = []

    def fetch(params):
        calls.append(params)
        if len(calls) == 1:
            raise OSError("断网")
        start = params["startTime"] // BAR_MS
        return [[i * BAR_MS, 4, 5, 2, 3, 0, (i + 1) * BAR_MS - 1]
                for i in range(start, min(start + 1000, 1003))]

    bars, meta = diagnosis.fetch_history("BTCUSDT", days=167, now_ms=1002 * BAR_MS,
                                          offline=False, request=fetch)
    assert [c["startTime"] for c in calls] == [0, 0, 1000 * BAR_MS]
    assert all(c["limit"] == 1000 and c["endTime"] == 1002 * BAR_MS - 1 for c in calls)
    assert meta["complete"] and meta["fetched_bars"] == len(bars) == 1002
    assert meta["request_calls"] == 3


def test_cli_offline(research_output, cached, monkeypatch):
    end = cache_bars("btc")[311]["close_time"] + 1
    monkeypatch.setattr(sys, "argv", ["diagnosis", "--symbol", "BTCUSDT", "--days", "52",
                                     "--now-ms", str(end), "--offline"])
    request = Mock()
    monkeypatch.setattr(data, "request_page", request)
    research_output.mkdir(parents=True)
    (research_output / "flags_btc.json").write_text("保留")
    before = diagnosis.output_hashes()
    diagnosis.main()
    assert diagnosis.output_hashes() == before and len(before) == 1
    request.assert_not_called()
    out = research_output / "diagnosis"
    doc = json.loads((out / "flags_btc.json").read_text())
    assert len(doc["bars"]) == 312
    assert not any("weakening_filtered" in o for o in doc["opportunities"])
    assert json.loads((out / "coverage_btc.json").read_text())["complete"]
    assert not json.loads((out / "verdict.json").read_text())["coverage_complete"]
    assert (out / "profile.svg").read_text().startswith("<svg")
    for name in ("backtest", "diagnosis", "opportunities"):
        assert json.loads((out / f"{name}_btc.json").read_text())


def test_cli_explicit_online_failure(research_output, monkeypatch):
    request = Mock(side_effect=OSError("不记录网络详情"))
    monkeypatch.setattr(data, "request_page", request)
    monkeypatch.setattr(sys, "argv", ["diagnosis", "--online", "--symbol", "ARUSDT"])
    with pytest.raises(SystemExit):
        diagnosis.main()
    meta = (research_output / "diagnosis/coverage_ar.json").read_text()
    assert request.call_count == 2 and json.loads(meta)["failures"]
    assert "不记录网络详情" not in meta


def test_three_year_window_requires_complete_history(research_output, cached, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["diagnosis", "--days", "1095", "--symbol", "BTCUSDT"])
    with pytest.raises(SystemExit):
        diagnosis.main()
    out = research_output / "diagnosis3y"
    meta = json.loads((out / "coverage_btc.json").read_text())
    assert meta["expected_bars"] == 6570
    assert (meta["requested_start"], meta["requested_end"]) == (1699185600000, 1793793599999)
    assert not (out / "flags_btc.json").exists()
