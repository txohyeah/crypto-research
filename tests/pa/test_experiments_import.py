"""迁移清单、无副作用导入、独立解释器入口与 Node 检查。"""
from concurrent.futures import ProcessPoolExecutor
import importlib
import json
import multiprocessing.process
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from crypto_research.pa import experiments
from crypto_research.pa.paths import ROOT

MODULES = (
    "audit_sell_context", "browser_review_all_coins_v01", "build_all_coins_v01",
    "export_all_coins_v01", "export_ledger", "gen_ledger_chart", "gen_multi_coin_chart",
    "gen_scaleout_chart", "neighborhood_experiment_v6", "recalculate_capital_v03",
    "render_backtest_v03", "replay_flags_v03", "report_all_coins_v01",
    "report_experiment_ti_v01", "report_experiment_v5_v01", "report_experiment_v6",
    "report_flags_v03", "review_canvas_preview", "run_experiment_ti_v01",
    "run_experiment_v5_v01", "run_experiment_v6", "run_scaleout_v01", "sim_capital_abs",
    "statistics_experiment_v6", "trace_flag_candidate", "validate_review_v3",
    "weakening_experiment",
)
PACKAGE = experiments.__name__
FOLDER = Path(experiments.__file__).parent
SCRIPT = FOLDER / "check_all_coins_js_v01.js"


def test_experiment_inventory():
    assert {p.stem for p in FOLDER.glob("*.py")} == {*MODULES, "__init__", "_evidence"}
    assert {p.name for p in FOLDER.glob("*.js")} == {SCRIPT.name}


@pytest.mark.parametrize("name", (*MODULES, "_evidence"))
def test_import_is_inert(name, monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        pytest.fail(f"{name} 导入时执行外部操作 {args!r}")

    # conftest 已阻断 DNS 和连接。重新执行模块，覆盖收集期间已加载的模块。
    before = sys.path.copy()
    optional = {"PIL", "playwright", "openpyxl"}
    already_loaded = optional.intersection(sys.modules)
    with monkeypatch.context() as patch:
        patch.setattr("builtins.open", forbidden)
        for attr in ("open", "mkdir", "unlink", "rename", "replace", "glob", "rglob"):
            patch.setattr(Path, attr, forbidden)
        patch.setattr(subprocess, "Popen", forbidden)
        patch.setattr(os, "system", forbidden)
        patch.setattr(ProcessPoolExecutor, "__init__", forbidden)
        patch.setattr(multiprocessing.process.BaseProcess, "start", forbidden)
        fullname = f"{PACKAGE}.{name}"
        module = (importlib.reload(sys.modules[fullname]) if fullname in sys.modules
                  else importlib.import_module(fullname))
    assert sys.path == before
    assert optional.intersection(sys.modules) == already_loaded
    assert capsys.readouterr() == ("", "")
    if name != "_evidence":
        assert callable(module.main)


@pytest.mark.parametrize("name", MODULES)
def test_module_help(name):
    result = subprocess.run(
        [sys.executable, "-m", f"{PACKAGE}.{name}", "--help"],
        env={**os.environ, "PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1"},
        cwd=ROOT, capture_output=True, text=True, timeout=45,
    )
    assert result.returncode == 0, result.stderr
    assert "--help" in result.stdout


def test_node_script_paths():
    code = SCRIPT.read_text()
    assert "process.argv[2]" in code
    assert all(value not in code for value in ("/root/", "/home/", "output/all_coins_v01"))


def test_node_syntax_and_argument(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("需要 Node 进行语法检查")
    subprocess.run([node, "--check", SCRIPT], cwd=tmp_path, check=True)
    missing = subprocess.run([node, SCRIPT], cwd=tmp_path, capture_output=True, text=True)
    assert missing.returncode == 2 and "Usage" in missing.stderr
    assert not list(tmp_path.iterdir())


def test_missing_comparison_does_not_create_baseline(tmp_path, monkeypatch):
    from crypto_research.pa.experiments import replay_flags_v03

    monkeypatch.setattr(replay_flags_v03, "PA_OUT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["replay_flags_v03", "--compare90"])
    with pytest.raises(FileNotFoundError, match="未验证"):
        replay_flags_v03.main()
    assert not list(tmp_path.iterdir())


def test_existing_registration_is_not_overwritten(tmp_path, monkeypatch):
    from crypto_research.pa.experiments import run_experiment_v6

    monkeypatch.setattr(run_experiment_v6, "OUT", tmp_path)
    registration = tmp_path / "pre_registration.json"
    original = json.dumps({"code_before": {"missing.py": "historical"}})
    registration.write_text(original)
    with pytest.raises(ValueError, match="未验证"):
        run_experiment_v6.preregister()
    assert registration.read_text() == original
