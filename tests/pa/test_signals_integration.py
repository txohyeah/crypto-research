import json
import re
from tech_indicators.pa_crypto.signals import run_signals
from .helpers import cache_bars


def test_render_decision_payload_no_new_band_and_null_hover_safe():
    from crypto_research.pa.render import render
    bars = cache_bars('ar')[:325]
    flags, state, signals = run_signals(bars)
    page = render(bars, flags.flags, {'market_label': 'SPOT ARUSDT 4h'}, state.states, state.notices,
                  state.states_reviewed, state.observations, state.candidate_resolutions, [], state.realtime,
                  signals.opportunities)
    payload = json.loads(re.search(r'const DATA=(.*);\nconst bars=', page).group(1))
    assert payload['opportunities'] == signals.opportunities
    assert 'signalSlots' in page and 'target_2r' in page and "buy?'#42c790':'#ed7485'" in page
    assert 'bottom=151' in page and 'v===null' in page
    assert 'fetch(' not in page and '<script src=' not in page
