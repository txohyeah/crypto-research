#!/usr/bin/env python3
"""MA20 回踩·或（1日）多空晨报。信号仓由已收盘日线回放，落盘只记录推送日期。"""

import argparse
import json
import os
import sqlite3
import sys
import tempfile
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from tech_indicators.ma20_pullback import _moving_averages
from tech_indicators.ma20_pullback_or1 import (
    ma20_pullback_or1_exit_reason_series,
    ma20_pullback_or1_signal_series,
)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / 'src'))

from crypto_research.config import load_settings, read_env_file
from crypto_research.crypto import CryptoRepository
from crypto_research.exceptions import DatabaseConnectionError

POOL = ('BTCUSDT', 'ETHUSDT', 'BNBUSDT', 'SOLUSDT', 'ARUSDT', 'DOGEUSDT')
SHANGHAI = ZoneInfo('Asia/Shanghai')
SECRETS = Path('/root/.qwenpaw/workspaces/default/.secrets')
GROUPS = {
    ('long', 'entry'): '做多｜买入信号',
    ('long', 'exit'): '做多｜卖出信号',
    ('short', 'entry'): '做空｜开仓信号',
    ('short', 'exit'): '做空｜平仓信号',
}


class ReadOnlyRepository(CryptoRepository):
    """沿用 fetch_ohlcv，避免路径错误时 SQLite 自动创建空库。"""

    def _connect(self):
        uri = self.settings.sqlite_path.resolve().as_uri() + '?mode=ro'
        conn = sqlite3.connect(uri, uri=True, timeout=30)
        conn.row_factory = sqlite3.Row
        return conn


def load_data(repo, expected):
    data = {}
    errors = []
    for symbol in POOL:
        frame = repo.fetch_ohlcv(exchange='binance', market_type='spot', symbol=symbol,
                                 timeframe='1d', limit=5000)
        latest = frame['open_time_utc'].iloc[-1][:10] if len(frame) else '无'
        if len(frame) < 61 or latest != expected:
            errors.append(f'{symbol} {len(frame)} 根，最新 {latest}，预期 {expected}')
        data[symbol] = frame
    if errors:
        raise ValueError('日线校验失败：' + '；'.join(errors))
    return data


@dataclass(frozen=True)
class Signal:
    # 仓位用入场信号日期表示，None 为空仓。
    state_before: str | None
    state_after: str | None
    event: str | None


def evaluate(frame, side):
    signals = ma20_pullback_or1_signal_series(frame, side).tolist()
    reasons = ma20_pullback_or1_exit_reason_series(frame, side).tolist()
    dates = frame['open_time_utc']
    entry_i = entry_date = None
    # 回放至最新根，仅返回最后一次状态转换。信号次日收盘建仓。
    before = event = None
    for i in range(60, len(frame)):
        before, event = entry_date, None
        if entry_i is None:
            if signals[i]:
                entry_i = i
                entry_date = dates.iloc[i][:10]
                event = 'entry'
        elif i >= entry_i + 2 and reasons[i] is not None:
            entry_i = entry_date = None
            event = 'exit'
    return Signal(before, entry_date, event)


def describe(frame, side, event):
    ma20, ma60 = _moving_averages(frame['close'])
    today, prev, slow = ma20.iloc[-1], ma20.iloc[-2], ma60.iloc[-1]
    close = frame['close'].iloc[-1]
    metrics = f'收盘 {close:.8g}，MA20 {today:.8g}，MA60 {slow:.8g}'
    long = side == 'long'
    if event == 'entry':
        field, label = ('low', '低点') if long else ('high', '高点')
        distance = abs(frame[field].iloc[-1] - today) / today
        return f'{metrics}，{label}距 MA20 {distance:.2%}'

    # 指标只返回 ma60_or_slope，以下仅展开已触发离场的文案。
    triggers = []
    if (close < slow if long else close > slow):
        triggers.append('收盘<MA60' if long else '收盘>MA60')
    if (today < prev if long else today > prev):
        triggers.append('MA20下行' if long else 'MA20上行')
    return f'{metrics}，前日 MA20 {prev:.8g}，触发 {"、".join(triggers)}'


def build_report(data, now, day, sent):
    groups = {key: [] for key in GROUPS}
    holdings = []
    updates = {}
    for symbol, frame in data.items():
        for side in ('long', 'short'):
            result = evaluate(frame, side)
            if result.state_after:
                label = '做多' if side == 'long' else '做空'
                holdings.append(f'{label} {symbol}（信号日期 {result.state_after}）')
            key = f'{side}:{symbol}'
            if result.event and sent.get(key) != day:
                detail = describe(frame, side, result.event)
                groups[side, result.event].append(f'{symbol}　{detail}')
                updates[key] = day

    if not updates:
        return f'{day} 今日无新信号', updates
    lines = [f'MA20 回踩·或（1日）｜{now:%Y-%m-%d %H:%M} Asia/Shanghai',
             f'最新已收盘日线（UTC） {day}']
    for key, rows in groups.items():
        if rows:
            lines.extend(['', GROUPS[key], *rows])
    lines.extend(['', '当前信号仓', *(holdings or ['无持仓'])])
    return '\n'.join(lines), updates


def save_state(path, sent):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False, encoding='utf-8') as tmp:
        try:
            json.dump({'version': 1, 'sent': sent}, tmp, indent=2)
            tmp.close()
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def post_json(url, payload, token=None):
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = f'Bearer {token}'
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers)
    with urllib.request.urlopen(req, timeout=15) as response:
        return json.load(response)


def push_feishu(text):
    try:
        webhook = SECRETS / 'feishu_webhook_url'
        if webhook.exists():
            resp = post_json(webhook.read_text().strip(),
                             {'msg_type': 'text', 'content': {'text': text}})
            return resp.get('code') == 0 or resp.get('StatusCode') == 0

        env = read_env_file(SECRETS / 'feishu_lark.env')
        target = SECRETS / 'feishu_target_chat'
        kind = 'chat_id'
        if not target.exists():
            target = SECRETS / 'feishu_target_open_id'
            kind = 'open_id'
        if not env or not target.exists():
            return False
        base = 'https://open.feishu.cn/open-apis'
        auth = post_json(base + '/auth/v3/tenant_access_token/internal',
                         {'app_id': env['LARK_APP_ID'], 'app_secret': env['LARK_APP_SECRET']})
        if auth.get('code') != 0 or not auth.get('tenant_access_token'):
            return False
        msg = {'receive_id': target.read_text().strip(), 'msg_type': 'text',
               'content': json.dumps({'text': text})}
        resp = post_json(f'{base}/im/v1/messages?receive_id_type={kind}', msg,
                         auth['tenant_access_token'])
        return resp.get('code') == 0
    except Exception:
        # 请求异常及服务端响应可能包含凭据，不输出原文。
        return False


def main(argv=None, now=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, default=ROOT / 'data/crypto.db')
    parser.add_argument('--state-file', type=Path, default=HERE / 'data/ma20_pullback_or1_state.json')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args(argv)
    now = (now or datetime.now(SHANGHAI)).astimezone(SHANGHAI)
    day = (now.astimezone(timezone.utc).date() - timedelta(days=1)).isoformat()
    try:
        repo = ReadOnlyRepository(load_settings(database=str(args.database)))
        data = load_data(repo, day)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    except (OSError, DatabaseConnectionError):
        print('本地日线读取失败', file=sys.stderr)
        return 1

    path = args.state_file
    try:
        state = json.loads(path.read_text()) if path.exists() else {'version': 1, 'sent': {}}
        if state['version'] != 1 or not isinstance(state['sent'], dict):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError):
        print('推送记录读取失败', file=sys.stderr)
        return 1

    message, updates = build_report(data, now, day, state['sent'])
    print(message, flush=True)
    if not updates or args.dry_run:
        return 0
    if not push_feishu(message):
        print('[push] 飞书推送失败或未配置通道', file=sys.stderr)
        return 1
    print('[push] 飞书推送成功')
    try:
        save_state(path, state['sent'] | updates)
    except OSError:
        print('推送记录写入失败', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
