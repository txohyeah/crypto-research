"""扫描与出图共用的末帧宏观预览。"""
from collections import deque

from tech_indicators.pa_crypto import config as cfg
from tech_indicators.pa_crypto.macro import preview_frames


def latest_preview(bars, bar_ms):
    """preview_frames 内部固定 4h。仅预览按等距索引重放，再恢复真实收盘时间。"""
    if bar_ms == cfg.BAR_MS:
        frames = deque(preview_frames(bars), maxlen=1)
        return frames[0] if frames else (None, None)

    replay = []
    close_times = {}
    for index, bar in enumerate(bars):
        start = index * cfg.BAR_MS
        end = start + cfg.BAR_MS - 1
        replay.append(dict(bar, open_time=start, close_time=end))
        close_times[end] = bar["close_time"]

    def restore(point):
        if point is None:
            return
        for key, value in point.items():
            if key.endswith("_at") and value is not None:
                point[key] = close_times[value]

    frames = deque(preview_frames(replay), maxlen=1)
    if not frames:
        return None, None
    fallback, preview = frames[0]
    restore(fallback)
    restore(preview)
    restore(preview.get("question"))
    return fallback, preview
