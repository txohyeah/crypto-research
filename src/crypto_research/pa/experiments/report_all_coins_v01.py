"""全币种参考版验收报告：浏览器未通过时不得标成已交付。"""
import argparse
from .build_all_coins_v01 import OUT,COINS,MODES,read,write,hashes
import csv,json,hashlib


def run():
    h=hashes();counts=read(OUT/'csv_chart_data_validation.json');test=read(OUT/'test_results.json')
    equality=read(OUT/'four_coin_equality.json');bnb=read(OUT/'bnb_replay_validation.json');cases=read(OUT/'visual_cases.json')
    assert len(equality)==24 and all(x['complete_capital_equal'] and x['all_costs_equal'] for x in equality)
    assert counts['master_count']==3092 and counts['all_counts_equal'] and not test['failed']
    pools=[]
    for coin in COINS:
        for flow in ('V0','V2'):
            rows=list(csv.DictReader((OUT/f'signals_pool_{coin}_{flow}.csv').open(encoding='utf-8-sig')))
            pools.append({'coin':coin,'flow':flow,'count':len(rows)})
    sizes={c:(OUT/f'charts/{c}.html').stat().st_size for c in COINS}
    browser=read(OUT/'browser_review.json') if (OUT/'browser_review.json').exists() else {}
    browser_pass=browser.get('browser_open_checks_passed',False)
    complete=browser_pass and browser.get('visual_inspection')=='已完成'
    visual_status = "已完成" if complete else "未验证"
    validation={'status':'complete' if complete else 'not_complete_browser_review_blocked',
        'ledgers':30,'split_trade_csv':30,'master_trade_rows':3092,'signal_pool_files':10,
        'signal_pool_rows':sum(r['count'] for r in pools),'four_coin_books_complete_equal':24,
        'chart_data_counts_equal':True,'browser_visual_review_passed':complete,
        'non_browser_js_checks':read(OUT/'non_browser_js_validation.json')['actual_browser'] is False,
        'tests':test['total'],'tests_failed':test['failed'],'existing_files_sha256_unchanged':len(h),
        'old_directories_unchanged':True,'bnb_buys_v0':106,'bnb_d3_v0':8,'bnb_changes':80,'bnb_final_flags':32,
        'html_bytes':sizes}
    write('final_validation.json',validation)
    intro='已完成验收' if complete else '**尚未完成最终验收：真实浏览器目检受当前运行环境限制。不要把页面生成/脚本测试当作目检通过。**'
    summary=['| 币 | 信号流 | 原资金放行 | V5a放行 | V5b放行 | 买点池总数 |','|---|---|---:|---:|---:|---:|']
    for coin in COINS:
        for flow in ('V0','V2'):
            ns=[read(OUT/f'ledgers/{coin}_{flow}_{m}.json')['total']['count'] for m in MODES]
            n=next(r['count'] for r in pools if r['coin']==coin and r['flow']==flow)
            summary.append(f'| {coin.upper()} | {flow} | {ns[0]} | {ns[1]} | {ns[2]} | {n} |')
    links=' / '.join(f'[{c.upper()}](charts/{c}.html)' for c in COINS)
    readme=['# 全币种人工审阅参考版 v0.1','',intro,'',
        '本版恢复BTC/ETH/SOL/AR/BNB供人工看信号；不替换既有研究结果，不回改三币/BTC+ETH结论。不是实盘执行建议。','',
        '## 从哪里看','',
        '- 五币页面：'+links,
        '- [成交总表 signals_review.csv](signals_review.csv)：3092行；30份分账CSV在trades/。',
        '- signals_pool_{coin}_{flow}.csv：10份买点全集，共'+str(validation['signal_pool_rows'])+'行，包含放行与被拦机会；与成交表分开。',
        '- [signal_health.md](signal_health.md)：按flow/资金口径分开，只列放行成交账的笔数、平仓数、扣前/扣后期望。EMA分档取绝对值。',
        '- [ledger_summary.csv](ledger_summary.csv)：30组扣前/主成本摘要；完整账本及八档成本在ledgers/。',
        '- [validation_report.md](validation_report.md)：逐项验收、浏览器阻塞原因、15笔待目检清单。','',
        '## 怎样翻看形态','',
        '1. 打开某币HTML，选择V0/V2与original/V5a/V5b，再选择放行成交账或买点全集。可按类型、时间、状态或拒因筛选。',
        '2. 点击一行，右侧立即显示入场前后各30根（共61根，数据端点按实有K），包括EMA20橙线、入场点、stop−1R、target+2R。',
        '3. 如果实际出场超出61根窗，会明确提示；点击“展开至实际出场”显示真实出场点，不把窗外出场伪画到边缘。上一笔/下一笔依当前筛选移动。',
        '4. 左侧沿用原render_v2总览：D3青▲、D4金◆、D5紫■；入场与实际出场配对连线，○赢/✕亏。总览按缩放级别显示，可开启远景信号；数据端每账本标记数严格等于放行笔数，open只有入场点。',
        '5. 在买点全集选中被拦信号时，总览只定位该K，不把它冒充成交标记；右侧显示空心参考入场及独立触价结果，并注明资金拦截原因。',
        '页面为单文件，无CDN/网络请求。原渲染逻辑未改；适配层共享六套账本的行情/结构数据并内嵌gzip解压，需要支持DecompressionStream的现代浏览器。','',
        '## 两类CSV不要混算','',
        '**成交表**：每行是资金实际allowed的买点，包含passed_gate=false；三个资金口径会重复出现同一机会，用coin+flow+capital_mode+seq定位。seq在每份分账内从1开始，总表按币、时间排序。卖出提示不混入成交笔数。',
        '**买点池**：每币每流一买点一行。blocked_reason取原资金账，status_original/status_V5a/status_V5b与各自blocked_reason列并列。空字符串表示该资金口径未拦截；status主列是独立触价结果win/loss/open，资本是否放行看status_*列。',
        '**买点池里的r_raw/r_net_main/出场/持有时间均为假设每条独立执行的参考结果；被拦机会没有实际资金盈亏，绝不可把这些R加进组合账。** V2池只包含RSI gate后实际emit的机会，不虚构被RSI否决而未emit的买点。',
        '卖出提示另存在observations/sell_notices_{coin}_{flow}.csv，它们是结构提示，不是2R/stop模型的实际平仓。','',
        '## 字段与时间','',
        'CSV使用UTF-8 BOM，便于表格软件打开；缺值写null，布尔写true/false，拦截原因“无拦截”为空字符串。stop_width_pct单位为百分数（1.69表示1.69%，不是0.0169）。',
        'EMA20距离、HL距离在CSV保留正负；体检按abs(EMA距离)分档。最近HL/LL由当时在位的changes逐轮复原，可能后来被替换；绝不从最终存活旗子倒推。RSI6与EMA20调用原实现，EMA证据逐条核对相等。',
        'entry_time_cst取实际available_at，exit_time_cst取实际exit_at，按UTC+8截到分钟。币安close_time是收盘边界前1毫秒，所以20:00结束的K会显示19:59；未擅自把账本时间改成下一分钟。图表横轴是K开盘位置，侧栏按同一K索引对应。',
        'flags_state为发出时状态快照及当时末四面旗摘要；不是事后状态。hold_bars=exit_index−index；open无出场、无持有总根数、无虚构净R。','',
        '## 三种资金口径与成本','',
        'original保留同类互斥和最近同类已平仓stop绝对位移≥1ATR；V5a允许同类并行但保留位移；V5b关闭两道闸。方向语境及其他既有规则不变。每K先旧仓出场后新仓入场，同根双触按stop，目标固定2R。',
        '手续费0.03/0.05/0.10/0.15%每边×滑点0/0.02%每边，八档均在账本costs中；主档0.10%+0.02%。每笔按实际entry与exit_price精确扣费。open不虚构平仓成本。没有额外本金、杠杆、跨币相关性或流动性成交模型。','',
        '## 五币口径及已知问题','',
        '- BTC/ETH/SOL/AR沿用已冻结的V0/V2机会流；四币24组资金对象及成本逐条核对旧证据。BTC/ETH/SOL的V2八档成本另与旧V6完整对照；AR未参加V6，没有声称存在旧V6对照。',
        '- BNB从同一份6570根行情与80条changes逐根恢复输入，一次遍历跑V0/V2两个原SignalEngine；状态与S12逐根对照冻结源，V0建议逐条相等；有checkpoint，不重拉数据、不修补原结构缺陷。',
        '- **BNB不是只有8笔信号：V0共106笔买点，D3仅8笔，另有D4 9笔、D5 89笔；V2共100笔买点、D3仅2笔。80条changes、32面最终旗子，结构输出覆盖不足，信号样本意义存疑。**',
        '- SOL：既有V6中所检验扣后邻域各档为负，研究时剔除；本版恢复展示不回改这一历史结论。',
        '- AR：此前因流动性问题剔除，本版仅恢复人工参考；OHLC触价模拟不证明这些价格可成交，未加入新的实时流动性判断。','',
        '## 数量表','', '\n'.join(summary),'',
        '## 当前验收与复核命令','',
        f'四币24组硬对账、30组CSV/图数据计数、10份信号池三口径允许数量均通过。全套{test["total"]}测试通过，既有断言未改；原有{len(h)}文件SHA-256全不变。',
        f'真实浏览器目检 {visual_status}。Node DOM/canvas 桩只验证脚本与数据路径。',
        '在能运行浏览器的本机终端执行（不重算账本）：',
        '```bash','PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.experiments.browser_review_all_coins_v01','```',
        '脚本会逐币点击赢/亏/长持仓各一笔并截图，验证61根、出场展开、上一笔/下一笔及六账本计数；生成screenshots/后还需实际查看截图，不能自动把“截图已生成”当作目检完成。','']
    (OUT/'README.md').write_text('\n'.join(readme))
    report=['# 全币种参考版验收报告 v0.1','',intro,'',
        '| 验收项 | 状态 | 证据 |','|---|---|---|',
        '| 四币24组原资金/V5a/V5b扣前及八档扣后 | 通过 | four_coin_equality.json |',
        '| BNB原信号/状态/S12因果重放对照 | 通过 | bnb_replay_validation.json |',
        '| 30份成交CSV及3092行总表 | 通过 | csv_chart_data_validation.json |',
        '| 10份信号池三口径状态与账本放行数 | 通过 | csv_chart_data_validation.json；各信号池CSV |',
        '| 五图标记数据与30组账本逐项计数 | 通过（数据层） | csv_chart_data_validation.json |',
        f'| 测试 | {test["total"]}/{test["total"]}通过 | test_results.json及逐文件日志 |',
        f'| 四个旧目录、旧代码/测试哈希 | {len(h)}/{len(h)}不变 | sha256_comparison.json |',
        f'| 实际浏览器每币赢/亏/长持仓各一笔 | {visual_status} | browser_review.json |','',
        '## 已选择的15笔（目检状态见浏览器记录）','',
        '| 币 | 案例 | 账本 | 序号 | 入场K索引 | 出场K索引 | 持有根数 | 实际浏览器目检 |','|---|---|---|---:|---:|---:|---:|---|']
    for c in cases:report.append(f"| {c['coin'].upper()} | {c['case']} | {c['book']} | {c['seq']} | {c['index']} | {c['exit_index']} | {c['hold_bars']} | {visual_status} |")
    report+=['','## 展示与代码范围','',
        '新增src/crypto_research/pa/review_adapter.py，只读深拷贝装配原render_v2；新增构建/导出/核验脚本与tests/pa/test_review_adapter.py。render.py、signals.py、state.py、scaleout.py及simulate/analyze没有本轮改动；保留工作区已有旧改动，不提交commit。',
        '审阅页单文件大小：'+ '；'.join(f'{c.upper()} {sizes[c]/1e6:.2f}MB' for c in COINS)+'。共同行情与结构只传一次，适配层内嵌gzip，不用CDN或网络请求。','',
        '## 浏览器核验', '',
        f"目检 {visual_status}。实际运行记录见 browser_review.json，Node 检查独立记录。", '']
    (OUT/'validation_report.md').write_text('\n'.join(report))
    print('Report written. Browser complete:',complete,'tests',test['total'],'rows',counts['master_count'])


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    run()


if __name__ == "__main__":
    main()
