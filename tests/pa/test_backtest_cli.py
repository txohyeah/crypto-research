import hashlib
import json
import subprocess
import sys

import pytest

from crypto_research.pa import backtest

# 5633c18，BTC/AR 各 540 根。比较全部逐笔字典及报告表行，保留原键序。
LEDGERS = {
    "btc": "79b1102b749ab737d7d2132e7f13dab5951508520053795e9d2b9fdd0c58be4d",
    "ar": "47d6feda8d20f5d98f58f9ec180db82a2631926ec39c5555ec4cebb708374bb1",
}


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False).encode()).hexdigest()


@pytest.mark.parametrize("name", ["backtest", "diagnosis", "experiments.weakening_experiment"])
def test_help(name):
    process = subprocess.run([sys.executable, "-m", f"crypto_research.pa.{name}", "--help"],
                             capture_output=True, text=True, check=True)
    assert "--help" in process.stdout


def test_backtest_cli(research_output, frozen, monkeypatch):
    before = {p: p.read_bytes() for p in frozen.glob("flags_*")}
    monkeypatch.setattr(sys, "argv", ["backtest"])
    backtest.main()
    assert all(p.read_bytes() == content for p, content in before.items())
    results, capitals, cutoffs, histories = {}, {}, {}, {}
    for coin, expected in LEDGERS.items():
        doc, bars = backtest.frozen_input(frozen, coin)
        histories[coin] = bars
        cutoffs[coin] = doc["meta"]["data_cutoff_utc"]
        raw = json.loads((frozen / f"backtest_signals_v02_{coin}.json").read_text())
        capital = json.loads((frozen / f"backtest_capital_signals_v02_{coin}.json").read_text())
        assert raw.pop("input_sha256") == capital.pop("input_sha256") == {
            k: hashlib.sha256(json.dumps(v, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
            for k, v in [("opportunities", doc["opportunities"]), ("bars", bars)]
        }
        assert digest([raw, capital]) == expected
        results[coin], capitals[coin] = raw, capital
    first = backtest.report(results, cutoffs)
    second = (frozen / "weakening/current-90-report.md").read_text()
    assert second == backtest.capital_report(results, capitals, cutoffs, histories)
    assert digest([s for s in first.splitlines() if s.startswith("|")]) == (
        "9483d7cad85020a073a1848681ad162fcf682ebcdd2b3f8842a8aef0bee81913")
    assert digest([s for s in second.splitlines() if s.startswith("|")]) == (
        "58612009f0287ee682e0e41bd18eb82eb6588851309dd2152ae8936759255b33")
    path = frozen / "flags_btc.json"
    altered = json.loads(path.read_text())
    altered["capital_decisions"] = []
    path.write_text(json.dumps(altered))
    with pytest.raises(ValueError, match="资金判定"):
        backtest.main()
