# 오프라인으로 다시 열기 — sw.js 가 index.html 과 hub/ 의 CSS·JS 를 모두 받아 두었는지, 끊긴 채로 다시 열어도 화면이 뜨는지
# 실행: PYTHONIOENCODING=utf-8 python _tests/pw_offline.py
import sys, os, re, asyncio
from playwright.async_api import async_playwright
import pwkit   # seen_whatsnew
BASE = os.environ.get('OTK_BASE', 'http://127.0.0.1:8765/otk-test/')  # 워크트리 검사: OTK_BASE=http://127.0.0.1:8765/<폴더>/
R = []
def check(name, ok, info=''):
    R.append((name, bool(ok), info)); print(('PASS ' if ok else 'FAIL ') + name + (f'  [{info}]' if info else ''))

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(channel='chrome')
        ctx = await b.new_context(viewport={'width': 390, 'height': 844}, service_workers='allow')
        await pwkit.seen_whatsnew(ctx)   # '이번에 바뀐 점' 창은 본 것으로 (pwkit)
        pg = await ctx.new_page()
        errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(BASE); await pg.wait_for_timeout(1500)
        await pg.evaluate("navigator.serviceWorker.ready")
        await pg.reload(); await pg.wait_for_timeout(2000)
        check('서비스 워커가 화면을 맡음', await pg.evaluate("!!navigator.serviceWorker.controller"))
        files = await pg.evaluate("""[...document.querySelectorAll('script[src],link[rel=stylesheet]')]
            .map(e => e.getAttribute('src') || e.getAttribute('href')).filter(u => u.startsWith('hub/'))""")
        cached = await pg.evaluate("""async fs => { const out = [];
            for (const f of fs) if (!await caches.match(new URL(f, location.href).href)) out.push(f); return out; }""", files)
        check(f'hub/ 파일 {len(files)}개가 모두 캐시에 있음', files and not cached, cached)

        await ctx.set_offline(True)
        errs.clear()
        await pg.reload(); await pg.wait_for_timeout(2500)
        check('오프라인 다시 열기: 오류 없음', not errs, errs[:3])
        check('오프라인 다시 열기: 코드가 다 실렸음(init·renderSearch·openSettings·syncNow)',
              await pg.evaluate("[init, renderSearch, openSettings, syncNow, openDay, toast].every(f => typeof f === 'function')"))
        check('오프라인 다시 열기: CSS 적용(머리 줄이 sticky)',
              await pg.evaluate("getComputedStyle(document.querySelector('.header')).position === 'sticky'"))
        check('오프라인 다시 열기: 달력이 그려짐', await pg.evaluate("document.querySelectorAll('#cal-grid *').length > 20"))
        await pg.evaluate("openSettings()"); await pg.wait_for_timeout(500)
        check('오프라인: 설정 창 열림', await pg.evaluate("document.getElementById('ov-settings').classList.contains('open')"))
        await ctx.set_offline(False)
        await b.close()
    n = sum(ok for _, ok, _ in R); print(f'SUMMARY {n} / {len(R)}')
    sys.exit(0 if n == len(R) else 1)

asyncio.run(main())
