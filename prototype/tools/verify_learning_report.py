"""Browser-check the integrated main report, including its automatic reload."""
import json
from pathlib import Path
import re
import time
from urllib.parse import unquote,urljoin,urlsplit
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'artifacts/report-learning-integration'/str(time.time_ns())


def inspect(page,run,active):
    section=page.locator('#human-learning-results');section.wait_for(state='attached')
    text=section.inner_text();body=page.locator('body').inner_text()
    assert not re.search(r'\?{3,}',body),'Corrupted visible report text'
    card=page.locator('.cards > div').nth(2).inner_text()
    total=int(page.locator('.cards > div').nth(2).locator('strong').inner_text().replace(',',''))
    categories=re.findall(r'(自己|過去的自己|舊地獄|中盤) ([\d,]+)',card)
    assert len(categories)==4 and sum(int(n.replace(',','')) for _,n in categories)==total,'Cumulative categories do not add up'
    counts=None
    if active.get('scope')=='main':
        counts=re.search(r'實際進入主訓練 PPO\s*(\d+) 局、([\d,]+) 筆新決策；最近第 (\d+) 次更新',text)
        assert counts,'Missing actual main PPO counters'
        games,rows,update=(int(v.replace(',','')) for v in counts.groups())
        accepted=[]
        for line in (run/'metrics.jsonl').read_text(encoding='utf-8').splitlines():
            record=json.loads(line);batch=record.get('human_learning') or {}
            if record['update']>update or not batch.get('games'):continue
            ledger=json.loads(Path(batch['ledger']).read_text(encoding='utf-8'))
            assert all(ledger[k]==batch[k] for k in ('update','games','rows','seeds','source_groups'))
            accepted.append(batch)
        assert sum(b['games'] for b in accepted)==games and sum(b['rows'] for b in accepted)==rows,'Displayed PPO counters differ from accepted batch ledgers'
        manifest=json.loads((Path(active['pool'])/'manifest.json').read_text(encoding='utf-8'))
        train={s['source'] for s in manifest['sources'] if s['split']=='train'}
        assert all(set(b['source_groups'])<=train for b in accepted),'Held-out source was counted as training'
        assert '課程效果證據' in text and '不是規則違規率' in body
        counts=dict(games=games,rows=rows,update=update)
    broken=[];links=0
    for anchor in page.locator('a').all():
        href=anchor.get_attribute('href') or '';uri=urlsplit(urljoin(page.url,href))
        if uri.scheme!='file':continue
        path=unquote(uri.path)
        if re.match(r'^/[A-Za-z]:/',path):path=path[1:]
        links+=1
        if not Path(path).is_file():broken.append(href)
    assert not broken,broken
    return dict(actual_main=counts,cumulative_total=total,local_links=links,broken_links=broken)


def main():
    OUT.mkdir(parents=True,exist_ok=False);results=[]
    focus=json.loads((ROOT/'ai_lab/reporting/focus.json').read_text(encoding='utf-8'));run=Path(focus['run'])
    active=json.loads((ROOT/'ai_lab/midgame/active-pool.json').read_text(encoding='utf-8'))
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge',headless=True,args=['--disable-gpu'])
        for width,height in ((1440,1000),(390,844)):
            page=browser.new_page(viewport=dict(width=width,height=height));errors=[];external=[]
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.on('request',lambda request:external.append(request.url) if request.url.startswith(('http://','https://')) else None)
            page.goto((ROOT.parent/'宣戰訓練報告.html').as_uri(),wait_until='load')
            checked=inspect(page,run,active)
            page.locator('#human-learning-results').screenshot(path=str(OUT/f'integrated-{width}.png'))
            if width==1440:
                page.wait_for_timeout(16000)
                assert page.locator('#human-learning-results').count()==1
                checked=inspect(page,run,active)
            assert not errors,errors;assert not external,external
            results.append(dict(width=width,section_present=True,errors=errors,external_requests=external,
                                automatic_reload_checked=width==1440,**checked))
            page.close()
        browser.close()
    (OUT/'browser-checks.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(results,ensure_ascii=False))


if __name__=='__main__':main()
