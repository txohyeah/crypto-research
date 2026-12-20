"""PA migration checks that run without the original checkout."""
import re
from pathlib import Path

from crypto_research.pa.paths import DOCS, ROOT

SOURCE_DOCS = {
    "archive/backtest-report-capital-v0.2.md",
    "archive/diagnosis-report-v0.2-before-flags-v03.md",
    "archive/signals-spec-v0.1.md",
    "backtest-delivery-v0.1.md",
    "backtest-report-v0.1.md",
    "backtest-report-v0.2.md",
    "capital-context-delivery-v0.3.md",
    "capital-delivery-v0.1.md",
    "capital-spec-v0.1.md",
    "capital-spec.md",
    "diagnosis-report-v0.1.md",
    "diagnosis-report-v0.2.md",
    "empirical-p-table-v2.md",
    "experiment-ti-v01.md",
    "experiment-v5-v01.md",
    "experiment-v6-cost-significance.md",
    "flag-candidate-root-cause.md",
    "flags-spec.md",
    "flags-v03-delivery.md",
    "mobile-landscape-chart-impl-log.md",
    "mobile-landscape-chart-plan.md",
    "render-review-v3.md",
    "render-temporal-delivery.md",
    "scaleout-spec.md",
    "sell-signal-banner-v0.3.md",
    "signals-delivery-v0.1.md",
    "signals-spec.md",
    "state-spec.md",
    "weakening-delivery-v0.2.md",
}
FORBIDDEN = (
    "pacrypto",
    "/root/.qwenpaw/workspaces/default/pa-crypto",
    "pa-crypto-4h",
    "pa_radar",
    "python3.10",
)


def test_no_legacy_references():
    violations = []
    for folder in (ROOT / "src/crypto_research/pa", DOCS):
        for path in folder.rglob("*"):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            content = path.read_text(encoding="utf-8")
            for token in FORBIDDEN:
                if token in content:
                    violations.append((path.relative_to(ROOT), token))
    assert not violations, violations


def test_document_inventory_and_index():
    assert len(SOURCE_DOCS) == 29
    assert "(docs/pa/README.md)" in (ROOT / "README.md").read_text(encoding="utf-8")
    index = (DOCS / "README.md").read_text(encoding="utf-8")
    for name in SOURCE_DOCS | {"archive/scaleout-v01-acceptance.md"}:
        assert (DOCS / name).is_file(), name
        assert f"]({name})" in index, name


def test_local_document_links():
    for path in DOCS.rglob("*.md"):
        for link in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
            if link.startswith(("https://", "http://")):
                continue
            name, _, anchor = link.partition("#")
            target = path.parent / name if name else path
            assert not Path(name).is_absolute() and target.exists(), (path, link)
            if anchor:
                assert f'id="{anchor}"' in target.read_text(encoding="utf-8"), (path, link)
