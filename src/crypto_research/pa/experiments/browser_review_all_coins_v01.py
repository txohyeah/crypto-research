"""真实浏览器逐币三笔检查；失败绝不标为验收通过，截图留待人工/视觉复核。"""
import argparse
from ..paths import OUT as PA_OUT
OUT=PA_OUT / 'all_coins_v01'
import json,shutil,traceback


def save(value):(OUT/'browser_review.json').write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')


def run():
    cases=json.loads((OUT/'visual_cases.json').read_text())
    result={'browser_open_checks_passed':False,'visual_inspection':'未完成','cases':[],'errors':[]}
    save(result)
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=shutil.which('chromium') or p.chromium.executable_path,
                headless=True,timeout=20000,args=['--no-sandbox','--disable-dev-shm-usage'])
            (OUT/'screenshots').mkdir(exist_ok=True)
            for coin in ['btc','eth','sol','ar','bnb']:
                page=browser.new_page(viewport={'width':1920,'height':1080});errors=[]
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.goto((OUT/f'charts/{coin}.html').resolve().as_uri(),wait_until='load',timeout=30000)
                page.wait_for_function('ready === true',timeout=30000)
                page.select_option('#book','V0/V5b')
                for case in [c for c in cases if c['coin']==coin]:
                    row=page.locator('#rows tr').nth(case['table_index']);row.click()
                    page.wait_for_function(f"document.getElementById('mini').dataset.entryIndex === '{case['index']}'")
                    before=page.locator('#mini').get_attribute('data-start');end=page.locator('#mini').get_attribute('data-end')
                    assert int(end)-int(before)+1==61
                    page.screenshot(path=str(OUT/f'screenshots/{coin}_{case["case"]}_local.png'),full_page=True)
                    outside=case['exit_index']>int(end)
                    if outside:
                        assert page.locator('#mini').get_attribute('data-exit-visible')=='false'
                        assert '在窗外' in page.locator('#miniCaption').inner_text()
                        page.locator('#expand').click()
                    assert page.locator('#mini').get_attribute('data-exit-visible')=='true'
                    page.screenshot(path=str(OUT/f'screenshots/{coin}_{case["case"]}_exit.png'),full_page=True)
                    details=page.locator('#detail').inner_text()
                    assert 'entry=' in details and 'stop=' in details and 'target=' in details and 'RSI6' in details
                    selected=page.locator('#counter').inner_text();page.locator('#next').click()
                    assert page.locator('#counter').inner_text()!=selected
                    page.locator('#prev').click();assert page.locator('#counter').inner_text()==selected
                    result['cases'].append(dict(case,browser_opened=True,row_clicked=True,mini61=True,
                        outside_exit_expanded=outside,exit_marker_visible=True,previous_next=True,console_errors=list(errors)))
                    save(result)
                # 六种资金账的实际浏览器payload数与原JSON一一核验。
                frame=next(f for f in page.frames if f!=page.main_frame)
                counts=frame.evaluate('DATA.series.map(s=>({n:s.opportunities.length,pairs:s.opportunities.filter(o=>o.exit_index!==null).length}))')
                for i,(flow,mode) in enumerate((f,m) for f in ['V0','V2'] for m in ['original','V5a','V5b']):
                    book=json.loads((OUT/f'ledgers/{coin}_{flow}_{mode}.json').read_text())
                    assert counts[i]['n']==len(book['trades']) and counts[i]['pairs']==book['total']['closed']
                page.select_option('#source','pool');assert page.locator('#rows tr').count()>0
                if coin=='btc':
                    page.set_viewport_size({'width':2560,'height':1440});page.screenshot(path=str(OUT/'screenshots/btc_2k.png'),full_page=True)
                assert not errors,errors
                page.close()
            browser.close()
        result['browser_open_checks_passed']=True
        result['visual_inspection']='截图已生成，尚需逐张视觉复核，不自动冒充目检完成'
        save(result);print('真实浏览器15笔操作检查通过；请复核screenshots后再作最终目检结论。')
    except Exception as exc:
        result['errors'].append({'type':type(exc).__name__,'message':str(exc)[-5000:]})
        result['visual_inspection']='未完成：浏览器运行受阻'
        save(result);print('浏览器验收未通过：'+type(exc).__name__);print(str(exc)[-1800:]);raise SystemExit(1)


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    run()


if __name__ == "__main__":
    main()
