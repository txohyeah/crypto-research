"""审核图布局契约与两尺寸Canvas坐标避让；浏览器像素目检另行核验。"""
import subprocess
from crypto_research.pa.render import _REVIEW_TEMPLATE

def test_viewport_flex_and_scroll_contract():
    css=_REVIEW_TEMPLATE.split('</style>')[0]
    for contract in ('height:100dvh','display:flex;flex-direction:column','flex:1 1 0;height:0',
                     'flex:0 0 clamp(190px,24vh,300px)','overflow:auto;overscroll-behavior:contain'):
        assert contract in css,contract
    assert 'height:62vh' not in css
    assert 'max-height:760px' not in css

def test_two_canvas_sizes_three_views(node, review_pages):
    from pathlib import Path
    driver = Path(__file__).with_name("review_layout_harness.js")
    page = review_pages / "review_v3_btc.html"
    r = subprocess.run([node, driver, page, "--capture"], capture_output=True, text=True, timeout=90)
    assert r.returncode == 0, r.stdout + r.stderr
