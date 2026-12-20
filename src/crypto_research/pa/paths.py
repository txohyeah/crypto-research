"""PA 应用路径。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data" / "pa"
OUT = ROOT / "output" / "pa"
DOCS = ROOT / "docs" / "pa"
