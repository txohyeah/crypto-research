from crypto_research.pa.render import render


def test_renderer_filter_mark_does_not_change_existing_bands():
    source = render([], [], {"market_label": "SPOT BTCUSDT 4h"})
    assert '#c7a4ff' in source and 'filter_reason' in source and 'effective_p' in source
    assert 'bottom=151' in source
