"""实验输入和迁移后两套源码的摘要，不生成历史期望值。"""
import hashlib
from pathlib import Path

from tech_indicators import pa_crypto

from ..paths import ROOT

INDICATORS = Path(pa_crypto.__file__).parent
INDICATOR_PREFIX = "tech_indicators/pa_crypto/"


def evidence_path(name):
    """清单以应用根为基准，指标库用包名定位。"""
    if name.startswith(INDICATOR_PREFIX):
        return INDICATORS / name.removeprefix(INDICATOR_PREFIX)
    return ROOT / name


def code_hashes():
    files = {INDICATOR_PREFIX + p.name: p for p in INDICATORS.glob("*.py")}
    package = Path(__file__).parent.parent
    files.update({str(p.relative_to(ROOT)): p for p in package.rglob("*.py")})
    return {name: hashlib.sha256(p.read_bytes()).hexdigest() for name, p in sorted(files.items())}


def verify_backtest_functions():
    """源提交 5633c18 的完整函数文本 SHA-256，保留内部空白。"""
    import ast

    expected = {
        "simulate": "4266bccc1436da601fcbd3324db042f115f9b9cce588e2f47a650f4bc429d3bc",
        "analyze": "19f7debcba0b5079ce5e91200417c6498206db38aeee8010dca767c325d6ff77",
    }
    source = (INDICATORS / "backtest.py").read_text()
    actual = {
        node.name: hashlib.sha256(ast.get_source_segment(source, node).encode()).hexdigest()
        for node in ast.parse(source).body
        if isinstance(node, ast.FunctionDef) and node.name in expected
    }
    if actual != expected:
        raise ValueError("独立回测函数与 5633c18 不一致")


def required_json(path):
    """历史证据缺失时阻断依赖该证据的步骤。"""
    import json

    if not path.is_file():
        raise FileNotFoundError(f"缺少历史证据，未验证：{path}")
    return json.loads(path.read_text(encoding="utf-8"))
