# mu:di 허브 — 12/4 코드 리뷰 검사. 실행: PYTHONIOENCODING=utf-8 python _tests/pw_review1204.py <캡처 폴더>
# 로컬 서버가 먼저 떠 있어야 한다: D:\workspace 에서 python -m http.server 8765 --bind 127.0.0.1
# [버그] 로 시작하는 검사는 리뷰에서 찾은 고장 — 고치기 전엔 FAIL 이 정상, 고친 뒤 PASS 로 확인한다.
# [흐름] 은 다시 깨지기 쉬운 사용자 흐름(기록 저장·백업 왕복·주 시작 요일·월 경계·탭 접기·배우 카드 작품 토글·설정 바뀐 점).
import sys, os, asyncio, json, re
from playwright.async_api import async_playwright
import pwkit
from pwkit import settle   # 고정 잠 대신: 요청이 다 끝나고 조용해질 때까지(길어도 원래 시간)
OUT = pwkit.out_dir()   # 인자 없으면 %TEMP%\mudi-tests\<시각>_<파일>\ (저장소 밖)
BASE = os.environ.get('OTK_BASE', 'http://127.0.0.1:8765/otk-test/')
R = []


def check(name, ok, info=''):
    R.append((name, bool(ok), info)); print(('PASS ' if ok else 'FAIL ') + name + (f'  [{info}]' if info else ''), flush=True)


async def page(b, prep=None):
    ctx = await b.new_context(viewport={'width': 390, 'height': 900}, service_workers='block', accept_downloads=True)
    await pwkit.netcache(ctx)   # github 데이터는 하루짜리 로컬 캐시에서
    await pwkit.seen_whatsnew(ctx)   # '이번에 바뀐 점' 창은 본 것으로 (pwkit)
    pg = await ctx.new_page(); pwkit.track(pg)
    errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.on('dialog', lambda d: asyncio.ensure_future(d.accept()))
    await pg.goto(BASE); await settle(pg, 1200)
    if prep:
        await pg.evaluate(prep); await pg.reload(); await settle(pg, 1200)
    await pg.evaluate("ensureCatalog()"); await settle(pg, 1500)
    return pg, errs


async def es(pg, js, arg=None):
    try: return await (pg.evaluate(js, arg) if arg is not None else pg.evaluate(js))
    except Exception as ex: return 'ERR ' + str(ex).splitlines()[0][:200]


# 앞으로 회차가 있는 작품 하나(이벤트 기간이 여러 날인 것 우선)
FIND_WORK = """(()=>{const ws=catalog('all').works.filter(w=>rowsOf(w).filter(s=>s.date>=todayStr).length>=5);
  const ev=ws.find(w=>eventsOf(w).some(e=>e.name&&e.endDate&&e.endDate>e.startDate&&e.endDate>=todayStr)); return (ev||ws[0]||{}).id||null})()"""


# ── 1. 리뷰에서 찾은 고장 ──
async def bugs(b):
    pg, errs = await page(b)
    wid = await es(pg, FIND_WORK)
    ds = await es(pg, "id=>rowsOf(catalog('all').works.find(w=>w.id===id)).find(s=>s.date>=todayStr).date", wid)
    # 남의 백업(또는 가져오기)으로 들어온 내 일정 — 아이콘·시각·id 에 태그/따옴표
    await es(pg, """([ds])=>{localStorage.setItem(HUB_NS+'custom',JSON.stringify([
        {id:'1);window.__xid=1;//',date:ds,time:'<b id=xtm>19:00</b>',name:'n',kind:'etc',icon:'<img src=x onerror="window.__xic=(window.__xic||0)+1">'}]));
      localStorage.setItem(HUB_NS+'mycal_open','cmp'); localStorage.setItem(HUB_NS+'mycal_mine','1');}""", [ds])
    await es(pg, "openSearch()"); await es(pg, f"pickSearch('work','{wid}')"); await pg.wait_for_timeout(500)
    await es(pg, "ds=>{_myCalYM=ds.slice(0,7); _myCalSel=null; myCalPick(ds)}", ds); await pg.wait_for_timeout(500)
    await pg.screenshot(path=os.path.join(OUT, 'rv_xss_cal.png'))
    check('[버그] 작은 달력·그날 상자: 내 일정 아이콘 태그가 실행되지 않음(escHtml) — search.js myCalBox/myCalDay x.icon',
          await es(pg, "window.__xic||0") == 0, await es(pg, "window.__xic||0"))
    check('[버그] 그날 상자: 내 일정 시각 태그가 글자로 보임 — search.js myCalDay x.time',
          await es(pg, "!document.getElementById('xtm')"))
    await es(pg, "(()=>{const r=document.querySelector('.mg-row.mine'); if(r) r.click(); try{closeCustom&&closeCustom()}catch(e){} })()")
    await pg.wait_for_timeout(300)
    check("[버그] 그날 상자: 내 일정 id 가 글자여도 onclick 코드가 되지 않음 — search.js openCustomForm('ds',${x.customId})",
          await es(pg, "window.__xid||0") == 0)
    await es(pg, "window.__xic=0; setMyView('list')"); await pg.wait_for_timeout(500)
    check('[버그] 목록 + 내 일정 줄(.ml-mine): 내 일정 아이콘 태그가 실행되지 않음 — search.js sessList mineAfter',
          await es(pg, "document.querySelectorAll('.ml-mine').length") > 0 and await es(pg, "window.__xic||0") == 0,
          await es(pg, "[document.querySelectorAll('.ml-mine').length, window.__xic||0]"))
    # 재관람 혜택: 정보만 작품이 공식 안내 이미지만 두고 card 가 없으면 이미지 경로 앞이 shows/ 가 아니다
    dw = await es(pg, "(()=>{const w=catalog('all').works.find(w=>(allPresets().find(p=>p.id===w.id)||{}).kind==='data'&&rowsOf(w).length); return w&&w.id})()")
    rw = await es(pg, """id=>{const o=infoOf; infoOf=w=>w.id===id?{...(o(w)||{}),rewatch:{images:['rw.png']}}:o(w);
      window._rwImgs=null; pickSearch('work',id); const r=(window._rwImgs||{})[id]; infoOf=o; return r}""", dw)
    check('[버그·낮음] 재관람 혜택: 정보만 작품 rewatch.images 만 있어도 경로는 shows/ 기준 — search.js rewatchRow base',
          isinstance(rw, list) and rw and rw[0] == 'shows/rw.png', [dw, rw])
    check('버그 검사 중 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()


# ── 2. 기록 저장 → 다시 열기, 백업 → 복원 왕복 ──
async def records(b):
    pg, errs = await page(b)
    w = await es(pg, """(()=>{const w=catalog('all').works.find(w=>(allPresets().find(p=>p.id===w.id)||{}).kind==='data'&&rowsOf(w).some(s=>s.date>todayStr));
      const s=rowsOf(w).find(s=>s.date>todayStr); return {id:w.id, ds:s.date, time:s.time||'', sid:s._showId||''}})()""")
    if not isinstance(w, dict):
        check('[흐름] 기록: 정보만 작품 찾기', False, w); await pg.context.close(); return
    # 한 장 예매(좌석·메모·가격), 같은 회차 한 장 더 양도(받은 사람)
    await es(pg, """w=>{openExtraRec(w.ds,w.time,w.id,w.sid); document.getElementById('xr-zone').value='B'; document.getElementById('xr-num').value='7';
      document.getElementById('xr-memo').value='첫 표 메모'; document.getElementById('xr-price').value='77000'; setXrState('book'); return xrSave()}""", w)
    await es(pg, """w=>{openExtraRec(w.ds,w.time,w.id,w.sid,'new'); document.getElementById('xr-zone').value='C'; document.getElementById('xr-num').value='9';
      setXrState('sold'); document.getElementById('xr-trans-to').value='친구'; return xrSave()}""", w)
    await pg.reload(); await settle(pg, 1500)
    got = await es(pg, """w=>(getAttended()[w.ds]||[]).filter(r=>r.appId===w.id).map(r=>[r.seatZone,r.seatNumber,r.memo,r.price,r.transferred,r.transferTo])""", w)
    check('[흐름] 기록 저장 → 다시 열기: 같은 회차 두 장(예매 B7 메모·가격 / 양도 C9 받은 사람) 그대로', got == [['B', 7, '첫 표 메모', 77000, False, ''], ['C', 9, '', None, True, '친구']], got)
    # 수정 후 다시 열기 — 첫 장 좌석만 바꾸면 메모는 남는다
    await es(pg, """w=>{const r=(getAttended()[w.ds]||[]).find(r=>r.appId===w.id&&!r.transferred); openExtraRec(w.ds,w.time,w.id,w.sid,r.rid);
      document.getElementById('xr-num').value='8'; return xrSave()}""", w)
    await pg.reload(); await settle(pg, 1500)
    got = await es(pg, "w=>(getAttended()[w.ds]||[]).filter(r=>r.appId===w.id).map(r=>[r.seatNumber,r.memo,r.transferred])", w)
    check('[흐름] 기록 고치기 → 다시 열기: 고친 칸만 바뀌고 메모·둘째 장은 그대로', got == [[8, '첫 표 메모', False], [9, '', True]], got)

    # 백업 왕복 — 예매·미정·옛 양도 예정(selling → 미정으로 읽음, 12/5)·양도·여러 장 + 회차 메모 + 내 일정
    key = await es(pg, "id=>recKeyOf(id)", w['id'])
    recs = [
        {'id': 'xa', 'date': w['ds'], 'time': w['time'], 'seatZone': 'B', 'seatNumber': 8, 'memo': '첫 표 메모', 'price': 77000, 'status': ''},
        {'id': 'xb', 'date': w['ds'], 'time': w['time'], 'seatZone': 'C', 'seatNumber': 9, 'status': '양도', 'transferTo': '친구'},
        {'id': 'xc', 'date': w['ds'], 'time': w['time'], 'seatZone': 'D', 'seatNumber': 1, 'status': '', 'selling': True, 'salePrice': 60000},
        {'id': 'xd', 'date': w['ds'], 'time': w['time'], 'status': '', 'tentative': True},
    ]
    await es(pg, """([k,recs])=>{localStorage.setItem(k,JSON.stringify(recs));
      localStorage.setItem(HUB_NS+'notes',JSON.stringify({'rv|k':{memo:'회차 메모'}}));
      localStorage.setItem(HUB_NS+'custom',JSON.stringify([{id:4242,date:todayStr,name:'점심',time:'12:00',kind:'etc',icon:'📌'}]));}""", [key, recs])
    before = await es(pg, "k=>[localStorage.getItem(k), localStorage.getItem(HUB_NS+'notes'), localStorage.getItem(HUB_NS+'custom')]", key)
    st0 = await es(pg, "w=>(getAttended()[w.ds]||[]).filter(r=>r.appId===w.id).map(r=>tkState(r))", w)
    await es(pg, "openSettings()"); await pg.wait_for_timeout(300)
    async with pg.expect_download() as di:
        await es(pg, "downloadBackup(false)")
    dl = await di.value; bpath = os.path.join(OUT, 'rv_backup.json'); await dl.save_as(bpath)
    # 기기에서 지운 뒤 덮어쓰기 복원
    await es(pg, "k=>{localStorage.removeItem(k); localStorage.removeItem(HUB_NS+'notes'); localStorage.removeItem(HUB_NS+'custom')}", key)
    await es(pg, "openSettings()"); await pg.wait_for_timeout(300)
    await pg.set_input_files('#restore-file', bpath); await pg.wait_for_timeout(500)
    await pg.click('#set-restore button:has-text("덮어쓰기")'); await pg.wait_for_timeout(2500)
    after = await es(pg, "k=>[localStorage.getItem(k), localStorage.getItem(HUB_NS+'notes'), localStorage.getItem(HUB_NS+'custom')]", key)
    st1 = await es(pg, "w=>(getAttended()[w.ds]||[]).filter(r=>r.appId===w.id).map(r=>tkState(r))", w)
    check('[흐름] 백업 → 지움 → 덮어쓰기 복원: 기록·회차 메모·내 일정 글자 그대로', after == before, [before, after] if after != before else '')
    check('[흐름] 백업 왕복: 여러 장 상태(예매·양도·옛 양도 예정=미정·미정) 그대로', st0 == st1 == ['book', 'sold', 'tent', 'tent'], [st0, st1])
    # 합치기 — 기기에 한 장 고친 상태에서 같은 백업을 합치면 기기 쪽(고친 것)이 남고 장 수는 늘지 않는다
    await es(pg, "k=>{const l=JSON.parse(localStorage.getItem(k)); l[0].memo='기기에서 고침'; localStorage.setItem(k,JSON.stringify(l))}", key)
    await es(pg, "openSettings()"); await pg.wait_for_timeout(300)
    await pg.set_input_files('#restore-file', bpath); await pg.wait_for_timeout(500)
    await pg.click('#set-restore button:has-text("합치기")'); await pg.wait_for_timeout(2500)
    m = await es(pg, "k=>JSON.parse(localStorage.getItem(k)).map(r=>[r.id,r.memo||''])", key)
    check('[흐름] 백업 합치기: 같은 표는 기기 값 유지·장 수 그대로', m == [['xa', '기기에서 고침'], ['xb', ''], ['xc', ''], ['xd', '']], m)
    check('기록·백업 중 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()


# ── 3. 주 시작 요일(일/월) — 작은 달력 칸·막대·고른 날 테두리 자리, 막대 누르기 ──
GEOM = """(()=>{const out={}; const cells=[...document.querySelectorAll('.mycal .mc-day')]; const grid=document.querySelector('.mycal .mc-grid');
  if(!cells.length) return 'no cells'; const g=grid.getBoundingClientRect(), cw=g.width/7;
  const head=[...grid.querySelectorAll('em')].map(e=>e.textContent);
  const colOf=c=>Math.round((c.getBoundingClientRect().left-g.left)/cw);
  const wantCol=ds=>{const d=new Date(ds+'T00:00:00').getDay(); return sunFirst()?d:(d+6)%7};
  out.head0=head[0]; out.colBad=cells.filter(c=>colOf(c)!==wantCol(c.dataset.ds)).map(c=>c.dataset.ds).slice(0,3);
  out.dowBad=cells.filter(c=>head[colOf(c)]!==DOW[new Date(c.dataset.ds+'T00:00:00').getDay()]).length;
  // 막대: 시작 칸 왼쪽과 막대 왼쪽, 끝 칸 오른쪽과 막대 오른쪽(±3px)
  out.barBad=[]; document.querySelectorAll('.mycal .mc-bar').forEach(bar=>{const w=bar.parentNode, days=w.dataset.days.split(','), br=bar.getBoundingClientRect();
    const i0=Math.round((br.left-2-g.left)/cw), i1=Math.round((br.right+2-g.left)/cw)-1; const a=cells.find(c=>c.dataset.ds===days[i0]), z=cells.find(c=>c.dataset.ds===days[i1]);
    if(!a||!z||Math.abs(a.getBoundingClientRect().left-br.left)>4||Math.abs(z.getBoundingClientRect().right-br.right)>4) out.barBad.push(bar.textContent.trim()+' '+days[i0]+'~'+days[i1]);});
  out.nbar=document.querySelectorAll('.mycal .mc-bar').length; return out})()"""


async def weekstart(b):
    for ws in ['sun', 'mon']:
        pg, errs = await page(b, f"localStorage.setItem(HUB_NS+'week_start','{ws}'); localStorage.setItem(HUB_NS+'mycal_open','cal'); localStorage.setItem(HUB_NS+'mycal_mine','')")
        wid = await es(pg, FIND_WORK)
        await es(pg, "openSearch()"); await es(pg, f"pickSearch('work','{wid}')"); await pg.wait_for_timeout(500)
        for _ in range(4):
            if await es(pg, "document.querySelectorAll('.mycal .mc-bar').length"): break
            await es(pg, "myCalMove(1)"); await pg.wait_for_timeout(150)
        gm = await es(pg, GEOM)
        ok = isinstance(gm, dict) and gm['head0'] == ('일' if ws == 'sun' else '월') and not gm['colBad'] and gm['dowBad'] == 0
        check(f'[흐름] 주 시작 {ws}: 작은 달력 머리 첫 요일·칸 요일 자리 맞음', ok, gm)
        check(f'[흐름] 주 시작 {ws}: 이벤트 막대가 시작~끝 칸 위에 놓임', isinstance(gm, dict) and gm['nbar'] > 0 and not gm['barBad'], gm)
        # 막대 오른쪽 끝을 누르면 그 아래 칸 날짜가 골라지고, 고른 날 테두리(.mc-selbg)가 그 칸 좌우에 맞음
        xy = await es(pg, "(()=>{const bars=[...document.querySelectorAll('.mycal .mc-bar')]; const bar=bars.find(b=>b.getBoundingClientRect().width>60)||bars[0]; const r=bar.getBoundingClientRect(); return [r.right-4, r.top+r.height/2]})()")
        if isinstance(xy, list):
            await pg.mouse.click(xy[0], xy[1]); await pg.wait_for_timeout(300)
        sel = await es(pg, """x=>{const c=document.querySelector(`.mycal .mc-day[data-ds="${_myCalSel}"]`); if(!c) return 'no sel '+_myCalSel; const r=c.getBoundingClientRect();
          const bg=document.querySelector('.mycal .mc-selbg'); const b=bg&&bg.getBoundingClientRect();
          return [r.left<=x&&x<=r.right+1, !!b&&Math.abs(b.left-r.left)<2&&Math.abs(b.right-r.right)<2, !!document.querySelector('.mycal .mg-day')]}""", xy[0] if isinstance(xy, list) else 0)
        check(f'[흐름] 주 시작 {ws}: 막대 누르면 그 아래 칸 날짜 고름·테두리 자리 맞음·그날 상자', sel == [True, True, True], sel)
        await pg.screenshot(path=os.path.join(OUT, f'rv_ws_{ws}.png'))
        check(f'주 시작 {ws} 중 페이지 오류 없음', not errs, errs[:3])
        await pg.context.close()


# ── 4. 월 경계(12월 → 1월) — 이동, 1/1 칸 자리, 해를 넘는 이벤트 막대 모서리 ──
async def monthedge(b):
    pg, errs = await page(b, "localStorage.setItem(HUB_NS+'mycal_open','cal'); localStorage.setItem(HUB_NS+'mycal_mine','')")
    w = await es(pg, """(()=>{const w=catalog('all').works.find(w=>{const r=rowsOf(w); return r.some(s=>s.date.startsWith('2026-12')&&s.date>=todayStr)&&r.some(s=>s.date.startsWith('2027-01'))});
      if(!w) return null; const r=rowsOf(w).map(s=>s.date).sort(); return {id:w.id, a:r.filter(d=>d.startsWith('2026-12')).pop(), z:r.find(d=>d.startsWith('2027-01'))}})()""")
    if not isinstance(w, dict):
        check('[흐름] 월 경계: 12월·1월 회차가 다 있는 작품', False, w); await pg.context.close(); return
    # 12월 마지막 회차 ~ 1월 첫 회차에 걸친 이벤트를 꾸며 넣는다
    await es(pg, """w=>{window._eR=eventsOf; eventsOf=x=>x.id!==w.id?_eR(x):_eR(x).concat([{name:'해넘이 위크',startDate:w.a,endDate:w.z}]);
      openSearch(); pickSearch('work',w.id); _myCalYM='2026-12'; renderSearch()}""", w)
    lab = "document.querySelector('.mycal .mc-nav span').textContent"
    l0 = await es(pg, lab)
    dec = await es(pg, "[...document.querySelectorAll('.mycal .mc-bar')].filter(b=>b.title==='해넘이 위크').map(b=>[b.classList.contains('cl'),b.classList.contains('cr')])")
    await es(pg, "myCalMove(1)"); l1 = await es(pg, lab)
    jan = await es(pg, "[...document.querySelectorAll('.mycal .mc-bar')].filter(b=>b.title==='해넘이 위크').map(b=>[b.classList.contains('cl'),b.classList.contains('cr')])")
    first = await es(pg, "(()=>{const g=document.querySelector('.mycal .mc-grid').getBoundingClientRect(), c=document.querySelector('.mycal .mc-day[data-ds=\"2027-01-01\"]'); return c?Math.round((c.getBoundingClientRect().left-g.left)/(g.width/7)):-1})()")
    want1 = await es(pg, "sunFirst()?5:4")   # 2027-01-01 은 금요일
    await es(pg, "myCalMove(-1)"); l2 = await es(pg, lab)
    check('[흐름] 월 경계: 12월 › → 2027년 1월, ‹ → 2026년 12월', [l0, l1, l2] == ['2026년 12월', '2027년 1월', '2026년 12월'], [l0, l1, l2])
    check('[흐름] 월 경계: 1/1 칸이 금요일 자리', first == want1, [first, want1])
    check('[흐름] 월 경계: 해를 넘는 이벤트 막대 — 12월 끝은 오른쪽 모서리 펴짐(cr), 1월 첫 주는 왼쪽(cl)',
          bool(dec) and dec[-1][1] is True and bool(jan) and jan[0][0] is True, [w, dec, jan])
    check('월 경계 중 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()


# ── 5. 작품 탭 접기 — 작품을 바꿔도·다시 열어도 유지 ──
async def tabfold(b):
    pg, errs = await page(b)
    ids = await es(pg, """(async()=>{const ws=catalog('all').works.filter(w=>(allPresets().find(p=>p.id===w.id)||{}).kind==='data'&&rowsOf(w).some(s=>s.date>=todayStr)).slice(0,2);
      for(const w of ws) await heartWork(w.id); renderTabs(); return ws.map(w=>w.id)})()""")
    await pg.wait_for_timeout(800)
    st = "(()=>{const h=document.querySelector('.header'), t=document.getElementById('tabs-tog'); return [h.classList.contains('tabs-fold'), h.classList.contains('tabs-open'), !t.hidden, getComputedStyle(document.getElementById('app-tabs')).display!=='none']})()"
    await es(pg, "setTabFold('fold')"); s0 = await es(pg, st)
    await es(pg, "toggleTabsOpen()"); s1 = await es(pg, st)
    if isinstance(ids, list) and len(ids) == 2:
        await es(pg, f"switchView('{ids[0]}')"); await pg.wait_for_timeout(300); await es(pg, f"switchView('{ids[1]}')"); await pg.wait_for_timeout(300)
    s2 = await es(pg, st)
    await es(pg, "switchView('cal')"); await pg.wait_for_timeout(200)
    await pg.reload(); await settle(pg, 1800); s3 = await es(pg, st)
    await es(pg, "toggleTabsOpen()"); await pg.reload(); await settle(pg, 1800); s4 = await es(pg, st)
    check('[흐름] 탭 접기: 접음 → 펼침 → 작품 두 번 바꿔도 펼친 채 → 다시 열어도 펼친 채 → 접고 다시 열면 접힌 채',
          [s0, s1, s2, s3, s4] == [[True, False, True, False], [True, True, True, True], [True, True, True, True], [True, True, True, True], [True, False, True, False]],
          [ids, s0, s1, s2, s3, s4])
    await es(pg, "setTabFold('fixed')"); s5 = await es(pg, st)
    check('[흐름] 탭 접기 끄면 단추 숨고 탭 줄 보임', s5[:1] == [False] and s5[2] is False and s5[3] is True, s5)
    check('탭 접기 중 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()


# ── 6. 배우 카드 작품 칩 (12/4 규칙) — 모두 켜짐에서 누르면 그것만, 그다음은 더하고 빼기, 하나 남은 것을 누르면 다시 모두.
#    배우마다 이 폰에 기억(HUB_NS+'actor_works'), 모두 켜면 지움, 사라진 작품 id 는 무시, 백업 합치기에서 기기 값 유지
async def actorworks(b):
    pg, errs = await page(b)
    # 찾기 화면과 같은 배우 목록(catalog.actors) 중 앞으로 회차가 있는 작품이 셋 이상인 배우(없으면 둘) + 둘 이상인 다른 배우
    acts = await es(pg, """[...catalog('all').actors.entries()].map(([n,ws])=>[n,ws.filter(w=>rowsOf(w).some(s=>s.date>=todayStr&&getActorFields(s).some(k=>s[k]===n))).length])
      .filter(x=>x[1]>=2).sort((a,b)=>b[1]-a[1]).slice(0,2).map(x=>x[0])""")
    if not isinstance(acts, list) or len(acts) < 2:
        check('[흐름] 배우 카드: 작품 둘 이상 배우 둘', False, acts); await pg.context.close(); return
    A, B = acts
    chips = "[...document.querySelectorAll('.srch-card-hd .srch-wk')].map(c=>c.getAttribute('aria-pressed')==='true'?1:0)"
    stored = "(()=>{try{return JSON.parse(localStorage.getItem(HUB_NS+'actor_works'))}catch(e){return 'bad'}})()"
    click = lambda i: es(pg, f"document.querySelectorAll('.srch-card-hd .srch-wk')[{i}].click()")
    await es(pg, "openSearch()"); await es(pg, "n=>pickSearch('actor',n)", A); await pg.wait_for_timeout(400)
    c0 = await es(pg, chips)
    n = len(c0) if isinstance(c0, list) else 0
    await click(1); c1 = await es(pg, chips)
    rowsOff = await es(pg, "(()=>{const off=[..._srchOffWorks]; return [...document.querySelectorAll('.srch-sess [data-w]')].filter(r=>off.includes(r.dataset.w)).length})()")
    check('[흐름] 배우 카드 작품 칩: 모두 켜짐에서 누르면 그 작품만 남고 나머지 회차는 빠짐',
          n >= 2 and c0 == [1] * n and c1 == [1 if i == 1 else 0 for i in range(n)] and rowsOff == 0, [A, c0, c1, rowsOff])
    await click(0); c2 = await es(pg, chips)
    await click(0); c3 = await es(pg, chips)
    check('[흐름] 배우 카드 작품 칩: 그다음은 누를 때마다 더하고 빼기',
          c2 == [1, 1] + [0] * (n - 2) and c3 == [0, 1] + [0] * (n - 2), [c2, c3])
    await click(1); c4 = await es(pg, chips); s4 = await es(pg, stored)
    check("[흐름] 배우 카드 작품 칩: 하나 남은 것을 누르면 다시 모두 켬(저장값도 지움)", c4 == [1] * n and (s4 is None or A not in s4), [c4, s4])
    # 기억 — 거름 → 다른 배우(그 배우는 모두) → 돌아옴 → 새로고침 뒤에도
    await click(0); f1 = await es(pg, chips); s1 = await es(pg, stored)
    await es(pg, "n=>pickSearch('actor',n)", B); await pg.wait_for_timeout(300); g = await es(pg, chips)
    await es(pg, "closeSearch()"); await es(pg, "openSearch()")
    await es(pg, "n=>pickSearch('actor',n)", A); await pg.wait_for_timeout(300); f2 = await es(pg, chips)
    await pg.reload(); await settle(pg, 1200); await es(pg, "ensureCatalog()"); await settle(pg, 1500)
    await es(pg, "openSearch()"); await es(pg, "n=>pickSearch('actor',n)", A); await pg.wait_for_timeout(400); f3 = await es(pg, chips)
    want = [1] + [0] * (n - 1)
    check("[흐름] 배우 카드 거른 상태 기억: 배우마다 저장(꺼 둔 작품 id), 다른 배우는 모두, 돌아와도·새로고침 뒤에도 그대로",
          f1 == want and isinstance(s1, dict) and len(s1.get(A, [])) == n - 1 and isinstance(g, list) and all(g) and f2 == want and f3 == want, [f1, s1, B, g, f2, f3])
    # 끝나서 사라진 작품 id 가 저장값에 있어도 무시 — 칩은 그대로, 오류 없음
    gone = await es(pg, """n=>{const m=JSON.parse(localStorage.getItem(HUB_NS+'actor_works'));m[n]=[...m[n],'show_gone_x'];localStorage.setItem(HUB_NS+'actor_works',JSON.stringify(m));
      pickSearch('actor',n);return [...document.querySelectorAll('.srch-card-hd .srch-wk')].map(c=>c.getAttribute('aria-pressed')==='true'?1:0)}""", A)
    await click(0); g2 = await es(pg, chips); s5 = await es(pg, stored)
    check('[흐름] 배우 카드 저장값의 사라진 작품 id 는 무시(칩 그대로, 모두 켜면 그 배우 저장값 지움)',
          gone == want and g2 == [1] * n and (s5 is None or A not in s5), [gone, g2, s5])
    keep = await es(pg, "HUB_KEEP.includes('actor_works')")
    check("[흐름] actor_works 는 백업 합치기에서 기기 값 유지(HUB_KEEP)", keep is True, keep)
    check('배우 카드 중 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()


# ── 7. 설정 '바뀐 점' — ♥ 작품만 펼치고 나머지 접기 ──
async def showdiff(b):
    pg, errs = await page(b)
    ids = await es(pg, "catalog('all').works.filter(w=>w.kind!=='extra').slice(0,3).map(w=>w.id)")
    diff = lambda: es(pg, """ids=>{localStorage.setItem(HUB_NS+'last_diff',JSON.stringify({at:Date.now(),works:ids.map((id,i)=>({id,name:'작품'+i,icon:'🎭',added:['2027-01-0'+(i+1)+' 19:30'],gone:[],cast:[],ev:[]}))}));
      openSettings(); const box=document.getElementById('set-diff'); const det=box.querySelector('details.sd-more');
      return [[...box.querySelectorAll(':scope > .sd-work .sd-work-hd')].map(h=>h.textContent.trim()), det?det.querySelector('summary').textContent.replace(/\\s+/g,' ').trim():null, det?det.querySelectorAll('.sd-work').length:0, det?det.open:null]}""", ids)
    d0 = await diff()
    check("[흐름] 설정 바뀐 점: ♥ 작품이 없으면 모두 펼침(접는 줄 없음)", isinstance(d0, list) and len(d0[0]) == 3 and d0[1] is None, d0)
    await es(pg, "id=>heartWork(id)", ids[1]); await pg.wait_for_timeout(800)
    d1 = await diff()
    check("[흐름] 설정 바뀐 점: ♥ 작품만 펼치고 나머지는 '다른 작품 2개'로 접힘",
          isinstance(d1, list) and d1[0] == ['🎭 작품1 ♥'] and d1[1] and d1[1].startswith('다른 작품 2개') and d1[2] == 2 and d1[3] is False, d1)
    check('바뀐 점 중 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()


# ── 8. 12/4 고친 것 — 다시 깨지지 않게 ──
XIMG = '<img src=x onerror="window.__xic=(window.__xic||0)+1">'


async def fixes(b):
    # (1) 사용자 글이 태그로 들어가지 않음 — 날짜 상세·달력·탭·설정 작품 목록·숨긴 공연·통계(백업 복원으로 들어온 값 전제)
    pg, errs = await page(b)
    ds = await es(pg, "todayStr")
    await es(pg, """([ds,X])=>{
      localStorage.setItem(HUB_NS+'custom',JSON.stringify([
        {id:'2);window.__xid=1;//',date:ds,time:'<b class=xinj>19:00</b>',name:'<b class=xinj>n</b>',kind:'show',icon:X,place:'<b class=xinj>p</b>',
         color:'red" onmouseover="window.__xid=1',comment:'<b class=xinj>c</b>',cast:'<b class=xinj>a</b>',seatZone:'<b class=xinj>A</b>'},
        {id:'3);window.__xid=1;//',date:ds,time:'<b class=xinj>9:00</b>',name:'<b class=xinj>e</b>',kind:'etc',icon:X}]));
      const apps=JSON.parse(localStorage.getItem(HUB_NS+'apps')||'[]');
      apps.push({id:'app_xss',name:X,icon:X,scheduleUrl:'x.json',appUrl:'',color:'#123456',recordsKey:HUB_NS+'xrec'});
      localStorage.setItem(HUB_NS+'apps',JSON.stringify(apps));
      localStorage.setItem(HUB_NS+'xrec',JSON.stringify([{id:'r1',date:ds,time:X,seatZone:X,memo:X,status:'양도',transferTo:X}]));
      localStorage.setItem(HUB_NS+'tab_fold','fixed');}""", [ds, XIMG])
    await pg.reload(); await settle(pg, 1500)
    await es(pg, "renderTabs(); renderCalendar(); setCalView('week'); renderCalendar(); setCalView('month'); renderCalendar()")
    await es(pg, "ds=>openDay(ds)", ds); await pg.wait_for_timeout(600)
    await pg.screenshot(path=os.path.join(OUT, 'rv_fix_xss_day.png'))
    await es(pg, "(()=>{const b=[...document.querySelectorAll('#ov-detail .ds-go')].find(x=>x.textContent.trim()==='수정 ›'); if(b) b.click()})()"); await pg.wait_for_timeout(400)
    await es(pg, "closeCustomForm(); openSettings()"); await pg.wait_for_timeout(300)
    await es(pg, "openHiddenApps()"); await pg.wait_for_timeout(300)
    await es(pg, "openStats()"); await pg.wait_for_timeout(300)
    await es(pg, "closeOverlays(); openSearch(); renderSearch()"); await pg.wait_for_timeout(300)
    got = await es(pg, "[window.__xic||0, window.__xid||0, document.querySelectorAll('.xinj').length]")
    check('[고침1] 내 일정·직접 추가 작품·기록의 글/아이콘/시각/id/색이 날짜 상세·달력·탭·설정·숨긴 공연·통계에서 태그·코드로 안 들어감', got == [0, 0, 0], got)
    check('고침1 중 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()

    # (3) 탭 접기 단추 N — 잠깐 열어 본 작품(_peekApp)은 빼고, 0 이면 숫자 없이
    pg, errs = await page(b)
    ids = await es(pg, """(async()=>{const ws=catalog('all').works.filter(w=>(allPresets().find(p=>p.id===w.id)||{}).kind==='data'&&rowsOf(w).some(s=>s.date>=todayStr)).slice(0,2);
      for(const w of ws) await heartWork(w.id); setTabFold('fold'); renderTabs(); return ws.map(w=>w.id)})()""")
    await pg.wait_for_timeout(800)
    tog = "(()=>{const t=document.getElementById('tabs-tog'); return [t.textContent, t.hidden]})()"
    t0 = t1 = t2 = None
    if isinstance(ids, list) and len(ids) == 2:
        t0 = await es(pg, tog)
        await es(pg, f"setVisibility('{ids[1]}','hide'); switchView('{ids[1]}')"); await pg.wait_for_timeout(300)
        t1 = await es(pg, tog)
        await es(pg, f"switchView('cal'); setVisibility('{ids[0]}','hide'); switchView('{ids[0]}')"); await pg.wait_for_timeout(300)
        t2 = await es(pg, tog)
    check("[고침3] 탭 접기 단추: 두 탭 '▾ 2' → 숨긴 작품 잠깐 열면 '▾ 1'(잠깐 연 탭 안 셈) → 보이는 탭 없이 잠깐 연 것만이면 '▾'(0 없음)",
          t0 == ['▾ 2', False] and t1 == ['▾ 1', False] and t2 == ['▾', False], [ids, t0, t1, t2])
    check('고침3 중 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()

    # (4) 날짜 상세 → 메모 → 취소/✕/바깥 → 날짜 상세는 남음. 저장은 날짜 상세 다시 그림
    pg, errs = await page(b)
    w = await es(pg, """(async()=>{const w=catalog('all').works.find(w=>(allPresets().find(p=>p.id===w.id)||{}).kind==='data'&&rowsOf(w).some(s=>s.date>=todayStr));
      await heartWork(w.id); const s=rowsOf(w).find(s=>s.date>=todayStr); return {id:w.id, ds:s.date}})()""")
    await pg.wait_for_timeout(800)
    memo_btn = "(()=>{const b=[...document.querySelectorAll('#ov-detail .ds-act')].find(x=>x.textContent.trim()==='회차 메모'); if(!b) return false; b.click(); return true})()"
    opened = lambda: es(pg, "[document.getElementById('ov-note').classList.contains('open'), document.getElementById('ov-detail').classList.contains('open')]")
    res = []
    if isinstance(w, dict):
        for how in ['cancel', 'x', 'bg']:
            await es(pg, "ds=>openDay(ds)", w['ds']); await pg.wait_for_timeout(400)
            ok = await es(pg, memo_btn); await pg.wait_for_timeout(300)
            a = await opened()
            if how == 'cancel': await pg.click('#ov-note .btn-cancel')
            elif how == 'x': await pg.click('#ov-note .custom-close')
            else: await pg.mouse.click(195, 15)
            await pg.wait_for_timeout(300)
            res.append([how, ok, a, await opened()])
        await pg.screenshot(path=os.path.join(OUT, 'rv_fix_memo_cancel.png'))
    check('[고침4] 날짜 상세 → 메모 → 취소·✕·바깥: 메모 창만 닫히고 날짜 상세는 남음',
          len(res) == 3 and all(r[1] is True and r[2] == [True, False] and r[3] == [False, True] for r in res), [w, res])
    if isinstance(w, dict):
        await es(pg, memo_btn); await pg.wait_for_timeout(300)
        await es(pg, "document.getElementById('note-memo-input').value='고침4 메모'"); await pg.click('#ov-note .btn-primary'); await pg.wait_for_timeout(600)
        sv = [await opened(), await es(pg, "[...document.querySelectorAll('#ov-detail .ds-memo p')].some(p=>p.textContent.includes('고침4 메모'))")]
    else: sv = None
    check('[고침4] 메모 저장하면 날짜 상세가 메모와 함께 다시 열림', sv == [[False, True], True], sv)
    check('고침4 중 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()

    # (5) 보기 필터 — 바깥(어두운 배경) 누르면 닫힘, 창 안을 누르면 안 닫힘
    pg, errs = await page(b)
    await es(pg, "openFilter()"); await pg.wait_for_timeout(400)
    await pg.click('#ov-filter .settings-title'); await pg.wait_for_timeout(200)
    f0 = await es(pg, "document.getElementById('ov-filter').classList.contains('open')")
    await pg.mouse.click(195, 15); await pg.wait_for_timeout(300)
    f1 = await es(pg, "document.getElementById('ov-filter').classList.contains('open')")
    check('[고침5] 보기 필터: 창 안 누르면 그대로, 바깥 누르면 닫힘', [f0, f1] == [True, False], [f0, f1])
    check('고침5 중 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()

    # (6) 날짜 상세 → 내 일정 '수정' — 폼은 맨 위(제목 보임)에서 열림. 앞서 아래로 내려 둔 채 닫았어도
    pg, errs = await page(b, """localStorage.setItem(HUB_NS+'custom',JSON.stringify([{id:5151,kind:'show',date:todayStr,time:'19:30',name:'고침6 공연',place:'어딘가',
      seatZone:'A',seatNumber:3,price:50000,vendor:'인터파크',cast:'가, 나',comment:'메모'}]))""")
    await es(pg, "openCustomForm(todayStr)"); await pg.wait_for_timeout(400)
    await es(pg, "(()=>{const s=document.getElementById('sheet-custom'); s.scrollTop=s.scrollHeight})()")
    await es(pg, "closeCustomForm(); openDay(todayStr)"); await pg.wait_for_timeout(400)
    await es(pg, "(()=>{const b=[...document.querySelectorAll('#ov-detail .ds-go')].find(x=>x.textContent.trim()==='수정 ›'); if(b) b.click()})()")
    await pg.wait_for_timeout(700)
    sc = await es(pg, """(()=>{const s=document.getElementById('sheet-custom'), t=document.getElementById('custom-form-title').getBoundingClientRect(), r=s.getBoundingClientRect();
      return [document.getElementById('ov-custom').classList.contains('open'), document.getElementById('custom-form-title').textContent, s.scrollTop, t.top>=r.top-1&&t.bottom<=innerHeight]})()""")
    await pg.screenshot(path=os.path.join(OUT, 'rv_fix_custom_top.png'))
    check("[고침6] 날짜 상세 → 내 일정 '수정': 폼이 맨 위(scrollTop 0)·제목 보임", sc == [True, '내 일정 수정', 0, True], sc)
    check('고침6 중 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()

    # (7) 그날 상자 '목록에서 보기' — 바로 뒤 renderSearch 가 다시 그려도(늦게 온 공연 정보) 그날 줄 깜빡임 유지, 1.2초 뒤엔 꺼짐
    pg, errs = await page(b, "localStorage.setItem(HUB_NS+'mycal_open','cmp'); localStorage.setItem(HUB_NS+'mycal_mine','1')")
    wid = await es(pg, FIND_WORK)
    await es(pg, "openSearch()"); await es(pg, f"pickSearch('work','{wid}')"); await pg.wait_for_timeout(500)
    fl = await es(pg, """async()=>{const ds=[...new Set(_myCalT.shown.map(x=>x.s.date).filter(d=>d>=todayStr))].sort()[3]; _myCalYM=ds.slice(0,7); _myCalSel=ds; renderSearch();
      const go=document.querySelector('.mycal .mg-go'); if(!go) return 'no go'; go.click();
      const has=()=>{const el=document.querySelector(`.srch-sess > .srch-row[data-ds="${ds}"]`); return !!el&&el.classList.contains('flash')};
      const a=has(); renderSearch(); const b=has(); await new Promise(r=>setTimeout(r,400)); renderSearch(); const c=has();
      await new Promise(r=>setTimeout(r,1200)); renderSearch(); return [a,b,c,has()]}""")
    check("[고침7] 목록에서 보기 → 다시 그려도 그날 줄 깜빡임 유지(바로·0.4초 뒤), 1.2초 지나면 꺼짐", fl == [True, True, True, False], fl)
    check('고침7 중 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()


# ── 8. 12/4 사용자 결정 — 날짜 상세로 돌아오기·날짜 표기·전용 › 홈·빈 화면·찾기 안내 글 ──
async def day1204(b):
    pg, errs = await page(b)
    st = await es(pg, """async()=>{await addPresetById('app_ikkisup',true);renderFrames();await loadSeatPlans();
      const a=getApps().find(x=>x.id==='app_ikkisup');const R=(await fetch(a.scheduleUrl).then(r=>r.json())).filter(r=>r.date>=todayStr)[0];window._R=R;
      localStorage.setItem('ikkisup_records',JSON.stringify([{id:'e1',date:R.date,time:R.time,isBooked:true,status:'',seatFloor:'1층',seatZone:'B',seatNumber:5}]));
      saveCustom([{id:7171,date:R.date,time:'12:00',name:'돌아오기 검사',kind:'etc',icon:'📌'}]);renderCalendar();return R.date}""")
    if not isinstance(st, str):
        check('[12/4] 준비: 이끼숲·내 일정', False, st); await pg.context.close(); return
    opened = lambda ov: es(pg, f"[document.getElementById('{ov}').classList.contains('open'), document.getElementById('ov-detail').classList.contains('open')]")
    open_cf = "(()=>{const b=[...document.querySelectorAll('#ov-detail .ds-go')].find(x=>x.textContent.trim()==='수정 ›'); if(!b) return false; b.click(); return true})()"
    open_xr = "(()=>{const r=document.querySelector('#ov-detail .tk-row.tap'); if(!r) return false; r.click(); return true})()"
    async def back():   # 폰 뒤로가기
        await pg.go_back(); await pg.wait_for_timeout(300)
    # 1 내 일정 폼: ✕ · 바깥 · 뒤로 · 저장 → 날짜 상세
    res = []
    for how in ['x', 'bg', 'back', 'save']:
        await es(pg, "closeOverlays(); openDay(_R.date)"); await pg.wait_for_timeout(400)
        ok = await es(pg, open_cf); await pg.wait_for_timeout(400); a = await opened('ov-custom')
        if how == 'x': await pg.click('#ov-custom .custom-close')
        elif how == 'bg': await pg.mouse.click(195, 10)
        elif how == 'back': await back()
        else:
            await es(pg, "document.getElementById('cf-name').value='돌아오기 저장'"); await es(pg, "saveCustomEvent()")
        await pg.wait_for_timeout(500)
        res.append([how, ok, a, await opened('ov-custom')])
    saved = await es(pg, "document.getElementById('sheet-content').textContent.includes('돌아오기 저장')")
    await pg.screenshot(path=os.path.join(OUT, 'rv_1204_custom_back.png'))
    check('[12/4] 날짜 상세 → 내 일정 수정 → ✕·바깥·뒤로·저장: 날짜 상세로 돌아옴(저장은 바뀐 이름으로 다시 그림)',
          all(r[1] is True and r[2] == [True, False] and r[3] == [False, True] for r in res) and saved is True, [res, saved])
    # 새 내 일정(+ 내 일정 → 취소)
    await es(pg, "closeOverlays(); openDay(_R.date)"); await pg.wait_for_timeout(400)
    await es(pg, "openCustomFormForDay()"); await pg.wait_for_timeout(400)
    await pg.click('#cf-cancel'); await pg.wait_for_timeout(500)
    nc = await opened('ov-custom')
    check('[12/4] 날짜 상세 → + 내 일정 → 취소: 날짜 상세로', nc == [False, True], nc)
    # 1 예매 기록 창: ✕ · 바깥 · 뒤로 · 저장 → 날짜 상세
    res = []
    for how in ['x', 'bg', 'back', 'save']:
        await es(pg, "closeOverlays(); openDay(_R.date)"); await pg.wait_for_timeout(400)
        ok = await es(pg, open_xr); await pg.wait_for_timeout(400); a = await opened('ov-extra-rec')
        if how == 'x': await pg.click('#ov-extra-rec .custom-close')
        elif how == 'bg': await pg.mouse.click(195, 10)
        elif how == 'back': await back()
        else: await es(pg, "saveExtraRec()")
        await pg.wait_for_timeout(600)
        res.append([how, ok, a, await opened('ov-extra-rec')])
    check('[12/4] 날짜 상세 → 표 줄(예매 수정) → ✕·바깥·뒤로·저장: 날짜 상세로 돌아옴',
          all(r[1] is True and r[2] == [True, False] and r[3] == [False, True] for r in res), res)
    # 날짜 상세가 아닌 곳에서 열면 지금처럼 닫히기만
    await es(pg, "closeOverlays()")
    await es(pg, "openCustomForm(_R.date, 7171)"); await pg.wait_for_timeout(400); await pg.click('#ov-custom .custom-close'); await pg.wait_for_timeout(400)
    o1 = await opened('ov-custom')
    await es(pg, "openExtraRec(_R.date,_R.time,'app_ikkisup','','e1')"); await pg.wait_for_timeout(400); await pg.click('#ov-extra-rec .custom-close'); await pg.wait_for_timeout(400)
    o2 = await opened('ov-extra-rec')
    check('[12/4] 날짜 상세 밖에서 연 내 일정 폼·기록 창은 닫으면 날짜 상세가 안 열림', o1 == [False, False] and o2 == [False, False], [o1, o2])
    # 4 '회차 메모' 버튼(12/6 관람 메모→회차 메모) + 5 날짜 머리 MM/DD(요)
    await es(pg, "closeOverlays(); openDay(_R.date)"); await pg.wait_for_timeout(500)
    btns = await es(pg, "[...document.querySelectorAll('#ov-detail .ds-acts .ds-act')].map(x=>x.textContent.trim())")
    check("[12/4] 날짜 상세 메모 버튼 글자 '회차 메모'", isinstance(btns, list) and '회차 메모' in btns and '메모' not in btns, btns)
    hd = await es(pg, """(()=>{const ds=_R.date, d=new Date(ds+'T00:00:00'), want=ds.slice(5,7)+'/'+ds.slice(8,10)+'('+DOW[d.getDay()]+')';
      const day=document.getElementById('sheet-date').textContent;
      openExtraRec(ds,_R.time,'app_ikkisup','');const xr=document.getElementById('xr-when').textContent;closeOverlays();
      localStorage.setItem(CAL_VIEW_KEY,'week');weekStart=sundayOf(new Date(ds+'T00:00:00'));renderCalendar();
      const wk=[...document.querySelectorAll('.wk-day-hd')].map(x=>x.firstChild.textContent.trim());localStorage.setItem(CAL_VIEW_KEY,'month');renderCalendar();
      return [want, day, xr, wk]})()""")
    ok5 = isinstance(hd, list) and hd[1] == hd[0] and (hd[0] + ' ') in hd[2] and hd[0] in hd[3] and all(__import__('re').fullmatch(r'\d\d/\d\d\(.\)', x) for x in hd[3])
    check("[12/4] 머리 날짜 MM/DD(요): 날짜 상세·기록 창·주간 머리", ok5, hd)
    # 8 '전용 ›' → 전용 페이지 홈 (수정 창 주소 아님), 표 줄은 그대로 그 표 수정
    await es(pg, "localStorage.setItem('ikkisup_records',JSON.stringify([{id:'e1',date:_R.date,time:_R.time,isBooked:true,status:''}]))")
    await es(pg, "jumpToApp('app_ikkisup',_R.date,_R.time,true); switchView('cal'); openDay(_R.date)"); await pg.wait_for_timeout(500)
    go = await es(pg, """(()=>{const g=[...document.querySelectorAll('#ov-detail .ds-go')].find(x=>x.textContent.includes('전용')); if(!g) return 'no go'; g.click();
      const a=getApps().find(x=>x.id==='app_ikkisup');
      return [document.getElementById('frame-app_ikkisup').src===new URL(a.appUrl,location.href).href, currentView, document.getElementById('ov-detail').classList.contains('open')]})()""")
    await es(pg, "switchView('cal')")
    check("[12/4] 날짜 상세 '전용 ›' → 전용 페이지 홈(?date·edit 없음), 날짜 상세 닫힘", go == [True, 'app_ikkisup', False], go)
    check('[12/4] 날짜 상세 검사 중 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()
    # 6 처음 빈 화면: 점선 상자·찾기 버튼은 있고 달력 아래 같은 안내 문장은 없음
    pg, errs = await page(b)
    await pg.wait_for_timeout(1500)
    em = await es(pg, """(()=>{const e=document.getElementById('hub-empty'), st=document.getElementById('status');
      return [getApps().filter(a=>a.id!==EXTRA_ID).length, !e.hidden, !!e.querySelector('button'), st.offsetParent!==null && st.textContent.includes('♡')]})()""")
    await pg.screenshot(path=os.path.join(OUT, 'rv_1204_empty.png'), full_page=True)
    check('[12/4] 처음 빈 화면: 점선 상자·찾기 버튼 보이고 달력 아래 ♡ 안내 문장 없음', em == [0, True, True, False], em)
    # 7 찾기 안내 글 = 오늘(M/D), 날짜가 바뀌면 바뀜
    await es(pg, "openSearch()"); await pg.wait_for_timeout(300)
    ph = await es(pg, """(()=>{const a=document.getElementById('srch-q').placeholder; const t=todayStr; todayStr='2027-01-09'; renderSearch();
      const b=document.getElementById('srch-q').placeholder; todayStr=t; renderSearch(); return [a, (+t.slice(5,7))+'/'+(+t.slice(8,10)), b]})()""")
    check("[12/4] 찾기 안내 글 '… · 날짜 (오늘 M/D)', 날이 바뀌면 바뀜",
          isinstance(ph, list) and ph[0] == f'공연 · 배우 · 이벤트 · 날짜 ({ph[1]})' and ph[2] == '공연 · 배우 · 이벤트 · 날짜 (1/9)', ph)
    check('[12/4] 빈 화면·찾기 중 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()


# ── 12/5 시안 B~H 반영 (알림 위·복사 글, 관심함 스위치, 회차 자세히 버튼 줄 고정, 이름 안 끊기·다크 주간 작품색,
#    다크 보라 채움 위 글자, 그날 상자, 누르는 영역·날짜 상세 머리 고정) ──
CONTRAST = """([fg, bg]) => { const c = document.createElement('canvas'); c.width = c.height = 1; const x = c.getContext('2d', {willReadFrequently: true});
  const px = col => { x.clearRect(0, 0, 1, 1); x.fillStyle = '#000'; x.fillStyle = col; x.fillRect(0, 0, 1, 1); return [...x.getImageData(0, 0, 1, 1).data]; };
  const L = ([r, g, b]) => [r, g, b].map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }).reduce((a, v, i) => a + v * [.2126, .7152, .0722][i], 0);
  const a = L(px(fg)), b = L(px(bg)); return Math.round((Math.max(a, b) + .05) / (Math.min(a, b) + .05) * 100) / 100; }"""


async def fix1205(b):
    pg, errs = await page(b)
    st = await es(pg, """async()=>{await addPresetById('app_ikkisup',true);
      for (const id of ['app_fated','show_sweeney2026','app_ever2026']) { try { await heartWork(id) } catch(e) {} }
      renderFrames();
      const a=getApps().find(x=>x.id==='app_ikkisup');const rows=(await fetch(a.scheduleUrl).then(r=>r.json())).filter(r=>r.date>=todayStr);
      const w=evWorkOf('app_ikkisup'); const R=rows.find(r=>eventsOf(w).some(e=>e.name&&evAt(e,r.date,r.time)))||rows[0]; window._R=R;
      localStorage.setItem('ikkisup_records',JSON.stringify([{id:'e1',date:R.date,time:R.time,isBooked:true,status:'',seatFloor:'1층',seatZone:'B',seatNumber:5}]));
      renderCalendar(); return R.date}""")
    if not isinstance(st, str):
        check('[12/5] 준비: 이끼숲 기록', False, st); await pg.context.close(); return
    await pg.wait_for_timeout(1500)
    # B 알림: 위쪽, 누르는 것 안 막음, 정보 복사는 복사한 글을 보여 줌
    await es(pg, "navigator.clipboard && (navigator.clipboard.writeText = t => (window.__clip = t, Promise.resolve()))")
    await es(pg, "copyEvTransfer('app_ikkisup', _R.date, _R.time || '', '', 'e1')"); await pg.wait_for_timeout(400)
    tb = await es(pg, """(()=>{const t=document.getElementById('toast'), r=t.getBoundingClientRect(), d=t.querySelector('.toast-detail'), cs=getComputedStyle(t);
      return {top: Math.round(r.top), bottom: Math.round(r.bottom), h: innerHeight, pe: cs.pointerEvents, show: t.classList.contains('show'),
        detail: d ? d.textContent : null, clip: window.__clip || null}})()""")
    check('[12/5 B] 알림이 화면 위쪽(top<40)에 뜨고 pointer-events:none', isinstance(tb, dict) and tb['show'] and tb['top'] < 40 and tb['bottom'] < tb['h'] / 2 and tb['pe'] == 'none', tb)
    check("[12/5 B] '정보 복사' 알림에 복사한 글이 그대로 보임", isinstance(tb, dict) and tb['detail'] and tb['detail'] == tb['clip'] and '1층' in tb['detail'], tb)
    await es(pg, "toast('보통 알림')")
    tp = await es(pg, "[document.getElementById('toast').textContent, !!document.querySelector('#toast .toast-detail')]")
    check('[12/5 B] 보통 알림엔 아래 글 없음(앞 알림 글이 남지 않음)', tp == ['보통 알림', False], tp)
    # C 관심함: ON/OFF 알약 대신 스위치
    await es(pg, "closeOverlays(); openHearts()"); await pg.wait_for_timeout(800)
    sw = await es(pg, """(()=>{const s=document.querySelector('.hp-row .hp-sw[role=switch]'); if(!s) return [document.querySelectorAll('.hp-vis').length];
      const a=s.getAttribute('aria-checked'), r=s.getBoundingClientRect(), af=getComputedStyle(s,'::after'), hh=Math.round(r.height - parseFloat(af.top) - parseFloat(af.bottom));
      s.click(); const s2=document.querySelector('.hp-row .hp-sw[role=switch]'); const b=s2.getAttribute('aria-checked'); s2.click();
      return [document.querySelectorAll('.hp-vis').length, !!s.querySelector('.fx-sw'), a, b, hh]})()""")
    check('[12/5 C] 관심함 보이기 켬/끔 = 스위치(role=switch, .fx-sw), ON/OFF 알약 없음, 눌러서 바뀜, 누르는 높이 ≥40',
          isinstance(sw, list) and len(sw) == 5 and sw[0] == 0 and sw[1] and sw[2] != sw[3] and sw[4] >= 40, sw)
    await es(pg, "closeHearts()")
    # D 회차 자세히: 버튼 줄이 창 바닥에 붙음(스크롤해도 보임)
    await es(pg, "closeOverlays(); openEvSess('app_ikkisup', _R.date, _R.time || '', '', 0)"); await pg.wait_for_timeout(600)
    ft = await es(pg, """(()=>{const sh=document.querySelector('#ov-ev .sheet'), f=sh.querySelector('.ev-foot'); if(!f) return 'no foot';
      const cs=getComputedStyle(f); sh.scrollTo(0,0); const r0=f.getBoundingClientRect(), s0=sh.getBoundingClientRect();
      return {pos: cs.position, bottom: cs.bottom, btns: f.querySelectorAll('button').length, scrollable: sh.scrollHeight > sh.clientHeight + 4,
        gap: Math.round(s0.bottom - r0.bottom), inView: r0.bottom <= innerHeight + 1}})()""")
    check('[12/5 D] 회차 자세히 버튼 줄 position:sticky·bottom:0, 맨 위에서도 창 바닥에 보임',
          isinstance(ft, dict) and ft['pos'] == 'sticky' and ft['bottom'] == '0px' and ft['btns'] >= 1 and abs(ft['gap']) <= 1 and ft['inView'], ft)
    await es(pg, "closeEvSheet()")
    # E 이름 중간에서 안 끊기: keep-all
    await es(pg, "closeOverlays(); openDay(_R.date)"); await pg.wait_for_timeout(700)
    wb = await es(pg, """(()=>{const g=sel=>{const e=document.querySelector(sel); return e?getComputedStyle(e).wordBreak:'none'};
      const t=document.createElement('div'); t.innerHTML='<span class="ev-sess-cast">a</span><div class="ev-cast">a</div>'; document.body.appendChild(t);
      const r=[g('#ov-detail .session-cast'), g('.ev-sess-cast'), g('.ev-cast')]; t.remove(); return r})()""")
    await es(pg, "closeOverlays(); setCalView('week')"); await pg.wait_for_timeout(600)
    wk = await es(pg, "(()=>{const e=document.querySelector('.wk-cast'); return e?getComputedStyle(e).wordBreak:'none'})()")
    check("[12/5 E] 캐스팅 이름 word-break:keep-all — 날짜 상세·주간·회차 자세히·이벤트 회차 줄",
          isinstance(wb, list) and wb + [wk] == ['keep-all'] * 4, [wb, wk])
    # E 다크 주간: 작품 이름·이벤트 칩 글자가 바탕과 4.5 이상 (어두운 작품색 FATED 등)
    await es(pg, "setTheme('dark'); setCalView('week')"); await pg.wait_for_timeout(500)
    cols = await es(pg, """(()=>{const bg=getComputedStyle(document.body).backgroundColor;
      return [...document.querySelectorAll('.wk-sess .wk-app, .wk-ev')].filter(e=>e.offsetParent && e.closest('.wk-sess') && !e.closest('.wk-sess.custom')).slice(0,40)
        .map(e=>[e.textContent.trim().slice(0,12), getComputedStyle(e).color, bg])})()""")
    bad = []
    for name, fg, bg in (cols if isinstance(cols, list) else []):
        c = await es(pg, CONTRAST, [fg, bg])
        if not isinstance(c, (int, float)) or c < 4.5: bad.append([name, fg, c])
    check('[12/5 E] 다크 주간 작품 이름·이벤트 칩 글자 대비 ≥4.5 (어두운 작품색 밝힘)', isinstance(cols, list) and len(cols) > 0 and not bad, [len(cols) if isinstance(cols, list) else cols, bad[:5]])
    # F 보라 채움 위 글자: 라이트·다크 모두 4.5 이상
    await es(pg, "setCalView('month')"); await pg.wait_for_timeout(300)
    for th in ['dark', 'light']:
        await es(pg, f"setTheme('{th}')"); await pg.wait_for_timeout(300)
        pairs = await es(pg, """(()=>{const t=document.createElement('div'); t.id='__oc';
          t.innerHTML='<button class="fab" style="position:static">+</button><button class="btn-primary">저장</button><div class="rs-btns"><button class="pri">저장</button></div>'+
            '<button class="srch-btn on">a</button><button class="srch-chip on">a</button><div class="mc-day today"><span class="mc-n">5</span></div>';
          document.body.appendChild(t);
          const out=[...t.querySelectorAll('button, .mc-n')].map(e=>{const cs=getComputedStyle(e); return [e.className, cs.color, cs.backgroundColor]});
          t.remove();
          const d=document.querySelector('.cal-cell.today .date-num'), w=document.querySelector('.cal-cell.today .date-wrap');
          if (d && w) out.push(['today', getComputedStyle(d).color, getComputedStyle(w).backgroundColor]);
          return out})()""")
        low = []
        for name, fg, bg in (pairs if isinstance(pairs, list) else []):
            c = await es(pg, CONTRAST, [fg, bg])
            if not isinstance(c, (int, float)) or c < 4.5: low.append([name, fg, bg, c])
        check(f'[12/5 F] {th}: 보라 채움 위 글자(오늘·＋·저장·켠 버튼 — 12/6 ev-btn.mine 없앰) 대비 ≥4.5', isinstance(pairs, list) and len(pairs) >= 7 and not low, [len(pairs) if isinstance(pairs, list) else pairs, low])
    # H 날짜 상세 머리(날짜·✕) 고정
    await es(pg, "closeOverlays(); openDay(_R.date)"); await pg.wait_for_timeout(700)
    hd = await es(pg, """(()=>{const sh=document.getElementById('sheet-detail'), h=sh.querySelector('.sheet-date-row'); sh.scrollTo(0, 99999);
      return {pos: getComputedStyle(h).position, scrolled: sh.scrollTop, dy: Math.round(h.getBoundingClientRect().top - sh.getBoundingClientRect().top),
        bg: getComputedStyle(h).backgroundColor !== 'rgba(0, 0, 0, 0)'}})()""")
    check('[12/5 H] 날짜 상세 머리 sticky — 내려도 창 맨 위에 남고 바탕이 있음',
          isinstance(hd, dict) and hd['pos'] == 'sticky' and abs(hd['dy']) <= 1 and hd['bg'], hd)
    # H 누르는 영역: 이벤트 꼬리표·카드 링크·관심함 ♥ — 겉모습 그대로(투명) 높이 ≥32
    hit = """(sel)=>[...document.querySelectorAll(sel)].filter(e=>e.offsetParent).slice(0,6).map(e=>{const r=e.getBoundingClientRect(), a=getComputedStyle(e,'::after');
      return [e.className.split(' ')[0], Math.round(r.width - parseFloat(a.left||0) - parseFloat(a.right||0)), Math.round(r.height - parseFloat(a.top||0) - parseFloat(a.bottom||0)),
        a.content !== 'none' && a.content !== 'normal', a.backgroundColor]})"""
    hs = await es(pg, hit, '#ov-detail .session-evs .ev-tap')
    await es(pg, "closeOverlays(); showSearch()"); await pg.wait_for_timeout(500)
    await es(pg, "pickSearch('work','app_ikkisup')"); await pg.wait_for_timeout(800)
    hs2 = await es(pg, hit, '.srch-link, .srch-open, .srch-tag.go')
    await es(pg, "closeSearch(); openHearts()"); await pg.wait_for_timeout(700)
    hs3 = await es(pg, hit, '.hp-row .srch-heart')
    allh = [x for l in (hs, hs2, hs3) if isinstance(l, list) for x in l]
    small = [x for x in allh if not (x[3] and x[2] >= 32 and x[4] in ('rgba(0, 0, 0, 0)', 'transparent'))]
    check('[12/5 H] 누르는 영역 ≥32 높이(투명 ::after) — 날짜 상세 이벤트·카드 링크·관심함 ♥',
          isinstance(hs, list) and hs and isinstance(hs2, list) and hs2 and isinstance(hs3, list) and hs3 and not small, [allh[:2], small[:4]])
    check('[12/5] 검사 중 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()
    # F 360 폭: 작은 달력 머리 '2026년 12월' 한 줄 / G 그날 상자 — 날짜를 누르면 상자 전체가 보이게
    for W, H in [(360, 640), (390, 700)]:
        pg, errs = await page(b)
        await pg.set_viewport_size({'width': W, 'height': H})
        await es(pg, "async()=>{await addPresetById('app_ikkisup',true); renderFrames()}"); await pg.wait_for_timeout(800)
        await es(pg, "setTheme('dark'); showSearch()"); await pg.wait_for_timeout(500)
        await es(pg, "pickSearch('work','app_ikkisup')"); await pg.wait_for_timeout(800)
        await es(pg, "setMyCal('cal')"); await pg.wait_for_timeout(500)
        one = await es(pg, """(()=>{const s=document.querySelector('.mc-nav span'); return s ? [s.textContent.trim(), s.getClientRects().length, document.documentElement.scrollWidth] : null})()""")
        check(f'[12/5 F] {W}폭: 작은 달력 머리 월 제목 한 줄, 가로 스크롤 없음', isinstance(one, list) and one[1] == 1 and one[2] <= W, one)
        await es(pg, "_myCalSel = null; renderSearch(); scrollTo(0,0)"); await pg.wait_for_timeout(300)
        # 회차 있는 날 중 화면 아래쪽 칸을 사람처럼 눌러 본다
        await es(pg, "document.querySelector('.mc-hd').scrollIntoView({block:'end'})"); await pg.wait_for_timeout(300)
        ds = await es(pg, "(()=>{const d=[...document.querySelectorAll('.mc-day.on[data-ds]')]; const e=d[d.length-1]; return e?e.dataset.ds:null})()")
        if ds:
            await pg.click(f".mc-day[data-ds='{ds}']"); await pg.wait_for_timeout(1000)
        gv = await es(pg, """(()=>{const d=document.querySelector('.srch-sess .mg-day'); if(!d) return null; const r=d.getBoundingClientRect(), hd=document.querySelector('.header');
          const maxY=document.documentElement.scrollHeight-innerHeight;
          return {top: Math.round(r.top), bottom: Math.round(r.bottom), h: innerHeight, hdH: hd ? hd.offsetHeight : 0, atMax: scrollY >= maxY - 1}})()""")
        check(f'[12/5 G] {W}×{H}: 작은 달력 날짜를 누르면 그날 상자가 화면 안(머리 아래)에 다 보임',
              isinstance(gv, dict) and gv['bottom'] <= gv['h'] + 1 and (gv['top'] >= gv['hdH'] - 1 or gv['atMax']), [ds, gv])
        # G 그날 상자 줄: 캐스팅 둘째 줄이 첫 줄 이름 시작에 맞고, 이벤트는 다음 줄 회색
        await es(pg, "(()=>{for (const e of [...document.querySelectorAll('.mc-day.on[data-ds]')].reverse()) { _myCalSel=null; myCalPick(e.dataset.ds); if (document.querySelector('.srch-sess .mg-ev')) return e.dataset.ds } })()")
        ev = await es(pg, """(()=>{const rows=[...document.querySelectorAll('.srch-sess .mg-day .mg-row')]; const r=rows.find(x=>x.querySelector('.mg-ev'))||rows[0]; if(!r) return null;
          const c=r.querySelector('.mg-c'), e=r.querySelector('.mg-ev'), b=r.querySelector('.mg-b');
          const text3=getComputedStyle(document.body).getPropertyValue('--text3').trim();
          const probe=document.createElement('i'); probe.style.color=text3; document.body.appendChild(probe); const t3=getComputedStyle(probe).color; probe.remove();
          return {grid: getComputedStyle(b).display, cLeft: c && Math.round(c.getBoundingClientRect().left), eLeft: e && Math.round(e.getBoundingClientRect().left),
            eBelow: !!(c && e && e.getBoundingClientRect().top >= c.getBoundingClientRect().bottom - 2), eColor: e && getComputedStyle(e).color, t3}})()""")
        check(f'[12/5 G] {W}: 그날 상자 — 캐스팅 칸(.mg-c) 한 칸 격자, 이벤트는 캐스팅 아래 같은 시작선·회색(--text3)',
              isinstance(ev, dict) and ev['grid'] == 'grid' and ev['eLeft'] is not None and abs(ev['cLeft'] - ev['eLeft']) <= 1 and ev['eBelow'] and ev['eColor'] == ev['t3'], ev)
        check(f'[12/5] {W} 검사 중 페이지 오류 없음', not errs, errs[:3])
        await pg.context.close()


# ── 12/5 출시 전 리뷰 A — 날짜 창 맨 위·목록 양도 표시·백업 합치기·좌석 층·찾기에서 기록 창 ──
async def fix1205b(b):
    pg, errs = await page(b)
    await pg.set_viewport_size({'width': 360, 'height': 560})
    st = await es(pg, """async()=>{await addPresetById('app_narcissus2026',true); await addPresetById('app_ikkisup',true); renderFrames(); await loadSeatPlans();
      const rowsOf2=async id=>{const a=getApps().find(x=>x.id===id); return (await fetch(a.scheduleUrl).then(r=>r.json())).filter(r=>r.date>=todayStr).sort((a,b)=>(a.date+a.time).localeCompare(b.date+b.time))};
      const N=await rowsOf2('app_narcissus2026'), I=await rowsOf2('app_ikkisup');
      const I2=I.find(r=>N.some(n=>n.date===r.date)) || null;   // 날골과 같은 날 이끼숲 — 목록 '내 일정' 줄
      window._N=N; window._I2=I2;
      const nk=recKeyOf('app_narcissus2026'), ik=recKeyOf('app_ikkisup');
      localStorage.setItem(nk, JSON.stringify([
        {id:'n1',date:N[0].date,time:N[0].time,isBooked:true,status:'관람',seatFloor:'1층',seatZone:'C',seatNumber:7},
        {id:'n2',date:N[1].date,time:N[1].time,isBooked:true,status:'양도',transferTo:'트위터 양도 아주 긴 받은 사람',seatFloor:'1층',seatZone:'D',seatNumber:3},
        {id:'n3',date:N[2].date,time:N[2].time,isBooked:true,status:'관람',seatFloor:'1',seatZone:'E',seatNumber:9,memo:'옛 기록'}]));
      if (I2) localStorage.setItem(ik, JSON.stringify([{id:'i1',date:I2.date,time:I2.time,isBooked:true,status:'양도',transferTo:'트위터 양도 아주 긴 받은 사람',seatFloor:'1층',seatZone:'B',seatNumber:2}]));
      // 긴 날 — 내 일정 여러 개로 날짜 창이 넘치게
      saveCustom([...getCustom(), ...[1,2,3,4,5,6,7,8,11,12,13,14,15,16,17,18].map(i=>({id:9000+i, kind:'show', date:i>10?N[1].date:N[0].date, time:(10+i)+':00', name:'긴 날 '+i, place:'어딘가', color:COLOR_PALETTE[1], photoIds:[]}))]);
      renderCalendar(); return [N.length, !!I2]}""")
    if not isinstance(st, list):
        check('[12/5b] 준비: 날골·이끼숲 기록', False, st); await pg.context.close(); return
    await pg.wait_for_timeout(1000)
    # 1. 날짜 창 — 내려 두고 닫은 뒤 다른 날을 열면 맨 위 (창이 넘치게 낮은 화면)
    await pg.set_viewport_size({'width': 360, 'height': 420})
    sc = await es(pg, """async()=>{const ds=Object.keys(getAttended()).filter(k=>k>=todayStr).sort(); const sh=document.getElementById('sheet-detail'), w=ms=>new Promise(r=>setTimeout(r,ms));
      let best=null; for (const d of ds) { await openDay(d); const h=sh.scrollHeight-sh.clientHeight; if (!best || h>best[1]) best=[d,h]; closeOverlays(); }
      const other=window._N[1].date===best[0]?window._N[0].date:window._N[1].date;   // 둘 다 넘치는 날
      await openDay(best[0]); await w(300); sh.scrollTop=99999; const down=sh.scrollTop; document.getElementById('sheet-close').click(); await w(400);
      await openDay(other); await w(300); const top1=sh.scrollTop, otherH=sh.scrollHeight-sh.clientHeight; closeOverlays(); await w(400);
      await openDay(best[0]); await w(300); const top2=sh.scrollTop;
      // 날짜 창 → 기록 창 → 닫으면 날짜 창으로, 같은 날이면 내려 둔 자리 그대로
      sh.scrollTop=80; const kept0=sh.scrollTop; const r=(getAttended()[best[0]]||[])[0];
      openExtraRec(best[0], r.time||'', r.appId, '', r.rid); const recOpen=document.getElementById('ov-extra-rec').classList.contains('open');
      closeExtraRec(); await w(400);
      return {best, other, otherH, down, top1, top2, recOpen, back: document.getElementById('ov-detail').classList.contains('open'), kept0, kept: sh.scrollTop}}""")
    check('[12/5b 1] 날짜 창: 내려 두고 닫은 뒤 다른 날·같은 날을 열면 맨 위(scrollTop 0)',
          isinstance(sc, dict) and sc['down'] > 0 and sc['otherH'] > 100 and sc['top1'] == 0 and sc['top2'] == 0, sc)
    check('[12/5b 1] 날짜 창 → 기록 창 → 닫기: 날짜 창으로 돌아가고 자리 그대로',
          isinstance(sc, dict) and sc['recOpen'] and sc['back'] and sc['kept0'] > 0 and abs(sc['kept'] - sc['kept0']) <= 1, sc)
    so = await es(pg, """async()=>{closeOverlays(); const N=window._N, w=ms=>new Promise(r=>setTimeout(r,ms)), out={};
      openEvSess('app_narcissus2026', N[3].date, N[3].time, '', -1); await w(300); let sh=document.querySelector('#ov-ev .sheet'); sh.scrollTop=99999; out.evDown=sh.scrollTop; closeEvSheet();
      openEvSess('app_narcissus2026', N[4].date, N[4].time, '', -1); await w(300); out.evTop=sh.scrollTop; closeEvSheet();
      openExtraRec(N[0].date, N[0].time, 'app_narcissus2026', '', 'n1'); sh=document.querySelector('#ov-extra-rec .sheet'); sh.scrollTop=99999; out.recDown=sh.scrollTop; closeExtraRec();
      openExtraRec(N[2].date, N[2].time, 'app_narcissus2026', '', 'n3'); out.recTop=sh.scrollTop; closeExtraRec(); closeOverlays(); return out}""")
    check('[12/5b 1] 회차 자세히·기록 창도 다시 열면 맨 위', isinstance(so, dict) and so['evTop'] == 0 and so['recTop'] == 0 and (so['evDown'] > 0 or so['recDown'] > 0), so)
    await pg.set_viewport_size({'width': 360, 'height': 560})
    # 2. 작품 목록(내 일정 켬): 시각·날짜 칸엔 짧은 표시만 — 받은 사람 없음, 칸 밖으로 안 나감
    await es(pg, "closeOverlays(); showSearch()"); await pg.wait_for_timeout(500)
    await es(pg, "pickSearch('work','app_narcissus2026')"); await pg.wait_for_timeout(1000)
    if not await es(pg, "myMine()"): await es(pg, "toggleMyMine()")
    await pg.wait_for_timeout(600)
    mk = await es(pg, """(()=>[...document.querySelectorAll('.srch-sess .ml-mk')].map(m=>{const row=m.closest('.srch-row'), c=row.querySelector('.ml-c'), r=m.getBoundingClientRect(), p=m.parentElement===row?row.querySelector('.ml-t'):m.parentElement;
      return {t:m.textContent.trim(), mine: row.classList.contains('ml-mine'), over: m.scrollWidth - m.clientWidth, right: Math.round(r.right), colRight: Math.round(p.getBoundingClientRect().right), cLeft: c?Math.round(c.getBoundingClientRect().left):9999}}))()""")
    bad = [x for x in (mk if isinstance(mk, list) else []) if '트위터' in x['t'] or x['over'] > 1 or x['right'] > x['colRight'] + 1 or x['right'] > x['cLeft']]
    sold = [x for x in (mk if isinstance(mk, list) else []) if x['t'] == '양도']
    check("[12/5b 2] 목록 표 표시: '○ 양도'만(받은 사람 없음), 시각·날짜 칸 안에 — 카드 줄·내 일정 줄",
          isinstance(mk, list) and len(sold) >= (2 if st[1] else 1) and any(x['mine'] for x in sold) == st[1] and not bad, [len(mk) if isinstance(mk, list) else mk, sold[:2], bad[:3]])
    if await es(pg, "myMine()"): await es(pg, "toggleMyMine()")
    # 5. 찾기 → 회차 자세히 → 예매 기록: 뒤는 찾기 그대로, 닫으면 같은 자리
    await es(pg, "scrollTo(0, 500)"); await pg.wait_for_timeout(300)
    f5 = await es(pg, """async()=>{const N=window._N, w=ms=>new Promise(r=>setTimeout(r,ms)), y0=scrollY;
      openEvSess('app_narcissus2026', N[5].date, N[5].time, '', -1); await w(400);
      const btn=[...document.querySelectorAll('#ov-ev .ev-btn')].find(b=>/기록|수정/.test(b.textContent)); if(!btn) return 'no btn'; btn.click(); await w(800);
      const a={y0, rec: document.getElementById('ov-extra-rec').classList.contains('open'), search: !document.getElementById('home-search').hidden, y1: scrollY};
      closeExtraRec(); await w(300); a.searchAfter=!document.getElementById('home-search').hidden; a.y2=scrollY;
      // 저장해도 찾기 그대로
      openEvSess('app_narcissus2026', N[5].date, N[5].time, '', -1); await w(400);
      [...document.querySelectorAll('#ov-ev .ev-btn')].find(b=>/기록|수정/.test(b.textContent)).click(); await w(800);
      await saveExtraRec(); await w(600); a.searchSaved=!document.getElementById('home-search').hidden; a.daySaved=document.getElementById('ov-detail').classList.contains('open'); a.y3=scrollY;
      return a}""")
    check("[12/5b 5] 찾기 → 회차 자세히 → '예매 기록': 뒤는 찾기 화면 그대로, 닫거나 저장하면 찾기·같은 자리",
          isinstance(f5, dict) and f5['rec'] and f5['search'] and f5['searchAfter'] and f5['searchSaved'] and not f5['daySaved']
          and f5['y0'] > 0 and abs(f5['y1'] - f5['y0']) <= 2 and abs(f5['y2'] - f5['y0']) <= 2 and abs(f5['y3'] - f5['y0']) <= 2, f5)
    # 4. 층 고르기 작품의 옛 기록(seatFloor '1') — 아무것도 안 고치고 저장하면 좌석·메모 그대로
    f4 = await es(pg, """async()=>{closeOverlays(); const N=window._N, k=recKeyOf('app_narcissus2026');
      openExtraRec(N[2].date, N[2].time, 'app_narcissus2026', '', 'n3'); const floors=_xr.floors, shown=document.getElementById('xr-zone').value;
      await saveExtraRec(); const r=JSON.parse(localStorage.getItem(k)).find(x=>x.id==='n3');
      return {floors, shown, seat:[r.seatFloor, r.seatZone, r.seatNumber], memo:r.memo}}""")
    check("[12/5b 4] 층 고르기 작품 옛 기록(seatFloor '1') 그냥 저장 — 좌석 그대로, 메모에 안 붙음",
          isinstance(f4, dict) and f4['floors'] and f4['seat'] == ['1', 'E', 9] and f4['memo'] == '옛 기록', f4)
    # 3. 백업 합치기: id 있는 기록은 id 로만, id 없는 옛 기록은 회차+좌석이 같을 때만 같은 표
    f3 = await es(pg, """(()=>{const S={date:'2026-12-23',time:'20:00'};
      const dev=[{...S,id:1001,status:'관람'}], bak=[{...S,id:1001,status:'관람'},{...S,id:1002,isBooked:false},{...S,id:1003,status:'양도',transferTo:'A'}];
      const a=mergeVal(dev,bak).map(r=>r.id);
      const dev2=[{...S,seatFloor:'1층',seatZone:'B',seatNumber:3}], bak2=[{...S,seatFloor:'1층',seatZone:'B',seatNumber:3},{...S,seatFloor:'1층',seatZone:'B',seatNumber:4}];
      const b=mergeVal(dev2,bak2).map(r=>r.seatNumber);
      const c=mergeVal([{...S,id:'x1',memo:'기기',updatedAt:'2026-12-02'}],[{...S,id:'x1',memo:'백업',updatedAt:'2026-12-01'}]).map(r=>r.memo);
      return {a,b,c}})()""")
    check('[12/5b 3] 백업 합치기: 같은 회차 다른 id 표 모두 들어옴, id 없는 표는 회차+좌석이 같을 때만 하나로, 같은 id 는 새 쪽',
          isinstance(f3, dict) and sorted(f3['a']) == [1001, 1002, 1003] and f3['b'] == [3, 4] and f3['c'] == ['기기'], f3)
    check('[12/5b] 검사 중 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()


# ── 12/5 내 일정 폼 — 순서·[예매·미정·양도]·양도 내 일정 그리기·아이콘 한 줄·출연 끝 쉼표 ──
async def cform1205(b):
    pg, errs = await page(b)
    sd = os.path.join(OUT, 'cform1205'); os.makedirs(sd, exist_ok=True)
    await es(pg, "setTheme('light')")   # 캡처는 라이트
    rows_js = """()=>[...document.querySelectorAll('#sheet-custom .form-row')].filter(r=>r.offsetParent!==null).map(r=>{
        const el=r.querySelector('input:not([type=file]),textarea,#cf-st,#cf-icons,#cf-colors,#cf-photos-area'); return el?el.id:'?'})"""
    # 1. 순서 — 허브에 없는 공연 / 기타
    await es(pg, "async()=>{await openCustomForm(todayStr); setCfKind('show'); document.getElementById('cf-name').value='레드북'; cfNameInput(); document.getElementById('cf-sugg').hidden=true}")
    await pg.wait_for_timeout(400)
    order = await es(pg, rows_js)
    want = ['cf-name', 'cf-date', 'cf-time', 'cf-cast', 'cf-place', 'cf-st', 'cf-seat-zone', 'cf-price', 'cf-comment', 'cf-icons', 'cf-colors', 'cf-photos-area']
    look = await es(pg, """()=>{const $=id=>document.getElementById(id); return {ta:$('cf-comment').tagName, rows:$('cf-comment').rows, ph:$('cf-seat-zone').placeholder,
        lbl:$('cf-price').closest('.form-row').querySelector('.form-label').textContent, seg:[...document.querySelectorAll('#cf-st .seg-btn')].map(b=>b.textContent),
        segCls:$('cf-st').className, on:document.querySelector('#cf-st .seg-btn.on')?.textContent, tent:!!$('cf-tent'), trans:$('cf-trans-row').offsetParent!==null}}""")
    check('[12/5c 1] 내 일정 공연 칸 순서: 공연명→날짜→시간→출연→장소→[예매·미정·양도]→좌석→가격·예매처→메모→아이콘→색상→사진', order == want, order)
    check("[12/5c 1] 메모 여러 줄(textarea 3), 좌석 '열 (예: 2층 B)', '가격 · 예매처 (선택)', 세 칸 .seg-view.xr-st 예매 켜짐, 옛 #cf-tent 없음, 받은 사람 숨김",
          isinstance(look, dict) and look['ta'] == 'TEXTAREA' and look['rows'] == 3 and look['ph'] == '열 (예: 2층 B)' and look['lbl'] == '가격 · 예매처 (선택)'
          and look['seg'] == ['예매', '미정', '양도'] and 'xr-st' in look['segCls'] and look['on'] == '예매' and not look['tent'] and not look['trans'], look)
    await pg.screenshot(path=os.path.join(sd, 'form_show_390.png'), full_page=True)
    await es(pg, "setCfState('sold'); document.getElementById('cf-trans-to').value='트친 A'")
    sold_vis = await es(pg, "document.getElementById('cf-trans-row').offsetParent!==null && document.querySelector('#cf-st .seg-btn.on').textContent")
    check("[12/5c 2] 양도를 고르면 '받은 사람' 칸이 나온다", sold_vis == '양도', sold_vis)
    await es(pg, "document.getElementById('cf-trans-row').scrollIntoView({block:'center'})"); await pg.wait_for_timeout(200)
    await pg.screenshot(path=os.path.join(sd, 'form_sold_390.png'))
    await es(pg, "setCfKind('etc')"); await pg.wait_for_timeout(200)
    order_e = await es(pg, rows_js)
    check('[12/5c 1] 기타 일정 순서: 이름→날짜→시간→메모→아이콘→색상→사진 (기간 버튼 그대로)',
          order_e == ['cf-name', 'cf-date', 'cf-time', 'cf-comment', 'cf-icons', 'cf-colors', 'cf-photos-area'] and await es(pg, "document.getElementById('cf-multi').offsetParent!==null"), order_e)
    await es(pg, "closeCustomForm()")
    # 2. 세 상태 저장 → 다시 열기 (+ 옛 tentative)
    sv = await es(pg, """async()=>{const $=id=>document.getElementById(id), d=n=>{const t=new Date(todayStr+'T00:00:00'); t.setDate(t.getDate()+n); return t.getFullYear()+'-'+String(t.getMonth()+1).padStart(2,'0')+'-'+String(t.getDate()).padStart(2,'0')};
      saveCustom([{id:5101,kind:'show',date:d(2),time:'19:00',name:'옛 미정 공연',tentative:true,color:COLOR_PALETTE[0],photoIds:[]}]);
      const mk=async(name,st,to,ds)=>{await openCustomForm(ds); setCfKind('show'); $('cf-name').value=name; $('cf-time').value='19:30'; setCfState(st); if(to!=null) $('cf-trans-to').value=to; await saveCustomEvent();
        return getCustom().find(e=>e.name===name)};
      const A=await mk('상태 예매','book',null,d(3)), B=await mk('상태 미정','tent',null,d(4)), C=await mk('상태 양도','sold','트친 A',d(5));
      // 양도 → 받은 사람 적고 예매로 바꿔 저장하면 양도 정보가 남지 않는다
      const D=await mk('양도였다 예매','sold','지울 이름',d(6)); await openCustomForm(D.date,D.id); setCfState('book'); await saveCustomEvent(); const D2=getCustom().find(e=>e.id===D.id);
      const re={}; for (const [k,e] of [['A',A],['B',B],['C',C],['old',{id:5101,date:d(2)}]]) { await openCustomForm(e.date,e.id); re[k]=[_cfSt, document.querySelector('#cf-st .seg-btn.on').textContent, $('cf-trans-to').value, $('cf-trans-row').offsetParent!==null]; closeCustomForm(); }
      const pick=e=>({t:!!e.tentative, tr:!!e.transferred, to:e.transferTo||''});
      return {A:pick(A),B:pick(B),C:pick(C),D2:pick(D2),re, dates:[d(3),d(4),d(5)], cid:C.id}}""")
    ok3 = isinstance(sv, dict) and sv['A'] == {'t': False, 'tr': False, 'to': ''} and sv['B'] == {'t': True, 'tr': False, 'to': ''} \
        and sv['C'] == {'t': False, 'tr': True, 'to': '트친 A'} and sv['D2'] == {'t': False, 'tr': False, 'to': ''}
    check('[12/5c 2] 저장: 예매(둘 다 없음) / 미정(tentative) / 양도(transferred+transferTo), 예매로 바꾸면 양도 정보 지움', ok3, sv)
    check('[12/5c 2] 다시 열면 그 상태가 켜짐 — 양도는 받은 사람 칸·이름, 옛 tentative 일정은 미정',
          isinstance(sv, dict) and sv['re']['A'][:2] == ['book', '예매'] and sv['re']['B'][:2] == ['tent', '미정'] and sv['re']['C'] == ['sold', '양도', '트친 A', True]
          and sv['re']['old'][:2] == ['tent', '미정'] and not sv['re']['A'][3], sv.get('re') if isinstance(sv, dict) else sv)
    if not isinstance(sv, dict):
        await pg.context.close(); return
    ds = sv['dates'][2]
    # 3. 양도 내 일정 — 월 칩·주간·날짜 창·통계·작은 달력
    mo = await es(pg, """async(ds)=>{closeOverlays(); setCalView('month'); currentYear=+ds.slice(0,4); currentMonth=+ds.slice(5,7)-1; renderCalendar();
      const cards=[...document.querySelectorAll('#cal-days .sess-card')].filter(c=>c.textContent.includes('상태 양도'));
      const c=cards[0]; if(!c) return 'no chip'; const t=c.querySelector('.sess-card-time');
      const tent=[...document.querySelectorAll('#cal-days .sess-card')].find(c=>c.textContent.includes('상태 미정'));
      return {cls:c.className, line:getComputedStyle(t).textDecorationLine, op:getComputedStyle(c).opacity, arrow:c.querySelector('.sess-card-name b')?.textContent, tentCls: tent&&tent.className}}""", ds)
    check('[12/5c 3] 달력 월 칩: 양도 내 일정은 시각 줄긋기·흐리게·↪ (표 양도와 같음), 미정은 점선 그대로',
          isinstance(mo, dict) and 'transferred' in mo['cls'] and mo['line'] == 'line-through' and float(mo['op']) < 0.9 and mo['arrow'] == '↪' and 'tentative' in (mo['tentCls'] or ''), mo)
    await es(pg, "ds=>{const c=[...document.querySelectorAll('#cal-days .sess-card')].find(c=>c.textContent.includes('상태 양도')); c.closest('.cal-cell').scrollIntoView({block:'center'})}", ds)
    await pg.wait_for_timeout(200); await pg.screenshot(path=os.path.join(sd, 'month_sold_390.png'))
    wk = await es(pg, """(ds)=>{setCalView('week'); weekStart=sundayOf(new Date(ds+'T00:00:00')); renderCalendar();
      const r=[...document.querySelectorAll('#cal-week .wk-sess')].find(x=>x.textContent.includes('상태 양도')); const r2=[...document.querySelectorAll('#cal-week .wk-sess')].find(x=>x.textContent.includes('상태 미정'));
      const o={cls:r&&r.className, mark:r&&r.querySelector('.wk-mark')?.textContent, t2:r2&&r2.className}; setCalView('month'); return o}""", ds)
    check("[12/5c 3] 주간: 양도 내 일정 흐리게(.transferred) + '↪ 양도 · 트친 A'", isinstance(wk, dict) and 'transferred' in (wk['cls'] or '') and wk['mark'] == '↪ 양도 · 트친 A', wk)
    dy = await es(pg, """async(ds)=>{await openDay(ds); await new Promise(r=>setTimeout(r,300)); const row=[...document.querySelectorAll('#sheet-content .session-row')].find(x=>x.textContent.includes('상태 양도'));
      const st=row.querySelector('.tk-st'); return {cls:st.className, txt:st.textContent.trim(), to:row.querySelector('.tk-price').textContent.trim(), sold:row.querySelector('.tk-row').classList.contains('sold'), copy:!!row.querySelector('.tk-copy')}}""", ds)
    check("[12/5c 3] 날짜 창: '○ 양도'(회색 st-sold) + '→ 트친 A', 정보 복사 없음",
          isinstance(dy, dict) and 'st-sold' in dy['cls'] and dy['txt'] == '양도' and dy['to'] == '→ 트친 A' and dy['sold'] and not dy['copy'], dy)
    await pg.screenshot(path=os.path.join(sd, 'day_sold_390.png'))
    stt = await es(pg, """(ds)=>{closeOverlays(); const it=statsItems().filter(x=>x.name.startsWith('상태 ')); return Object.fromEntries(it.map(x=>[x.name,x.skip]))}""", ds)
    check("[12/5c 3] 통계: 양도 내 일정은 표 양도처럼 세지 않음(skip 'trans'), 미정 'tent', 예매 ''",
          isinstance(stt, dict) and stt.get('상태 양도') == 'trans' and stt.get('상태 미정') == 'tent' and stt.get('상태 예매') == '', stt)
    it = await es(pg, "ds=>myDayItems(ds).some(x=>x.name==='상태 양도')", ds)
    check("[12/5c 3] 찾기 내 일정: 양도한 공연 내 일정은 양도한 표처럼 빠짐(겹침 보기용)", it is False, it)
    # 배우 카드 작은 달력 — 그 배우 회차가 있는 날에 🎤 양도 내 일정과 🎻 예매 내 일정을 넣고 이모지를 본다
    ac = await es(pg, """async()=>{const w=catalog('all').works.find(w=>rowsOf(w).some(s=>s.date>todayStr&&getActorFields(s).some(k=>s[k])));
      const s=rowsOf(w).find(s=>s.date>todayStr&&getActorFields(s).some(k=>s[k])), actor=getActorFields(s).map(k=>s[k]).find(Boolean);
      const L=getCustom(); L.push({id:5201,kind:'show',date:s.date,time:'09:00',name:'양도 공연',icon:'🎤',transferred:true,transferTo:'B',color:COLOR_PALETTE[0],photoIds:[]},
                                {id:5202,kind:'show',date:s.date,time:'09:30',name:'예매 공연',icon:'🎻',color:COLOR_PALETTE[0],photoIds:[]}); saveCustom(L);
      localStorage.setItem(HUB_NS+'mycal_open','cmp'); localStorage.setItem(HUB_NS+'mycal_mine','1');
      openSearch(); pickSearch('actor', actor); await new Promise(r=>setTimeout(r,500)); _myCalYM=s.date.slice(0,7); renderSearch(); await new Promise(r=>setTimeout(r,400));
      const cell=document.querySelector('.mc-day[data-ds="'+s.date+'"]'); return {actor, ds:s.date, icons: cell?[...cell.querySelectorAll('.mc-r i')].map(i=>i.textContent):null}}""")
    check('[12/5c 3] 배우 카드 작은 달력: 양도 내 일정(🎤)은 이모지 없음, 예매 내 일정(🎻)은 있음',
          isinstance(ac, dict) and ac['icons'] is not None and '🎻' in ac['icons'] and '🎤' not in ac['icons'], ac)
    await es(pg, "saveCustom(getCustom().filter(e=>e.id!==5201&&e.id!==5202)); closeOverlays(); closeSearch()")
    # 백업 → 복원 왕복에 양도 칸이 그대로
    bk = await es(pg, """async(id)=>{const hub={}; backupKeys().forEach(k=>{if(k.startsWith(HUB_NS)) hub[k.slice(HUB_NS.length)]=localStorage.getItem(k)});
      _restoreData={app:'mu:di',format:1,at:new Date().toISOString(),device:'other',hub,apps:{}}; localStorage.removeItem(HUB_NS+'custom');
      await applyRestore('overwrite'); const e=getCustom().find(e=>e.id===id); return e&&[e.transferred,e.transferTo]}""", sv['cid'])
    check('[12/5c 3] 백업 → 지움 → 덮어쓰기 복원: 양도 내 일정(transferred·transferTo) 그대로', bk == [True, '트친 A'], bk)
    await pg.wait_for_timeout(1500); await pg.wait_for_load_state(); await pg.wait_for_timeout(1000)   # 복원 뒤 다시 불러온다(location.reload)
    await es(pg, "setTheme('light'); ensureCatalog()"); await settle(pg, 1000)
    # 4. 아이콘 한 줄 (360·390)
    for wd in (360, 390):
        await pg.set_viewport_size({'width': wd, 'height': 800})
        ic = await es(pg, """async()=>{await openCustomForm(todayStr); setCfKind('show'); const box=document.getElementById('cf-icons'), kids=[...box.children];
          box.closest('.form-row').scrollIntoView({block:'center'}); const inp=document.getElementById('cf-icon-own'), b0=kids[0].getBoundingClientRect(), ib=inp.getBoundingClientRect();
          const out={n:kids.length-1, tops:[...new Set(kids.map(k=>Math.round(k.getBoundingClientRect().top)))].length, right:Math.round(kids.at(-1).getBoundingClientRect().right), boxR:Math.round(box.getBoundingClientRect().right),
            w:[Math.round(b0.width),Math.round(ib.width),Math.round(b0.height),Math.round(ib.height)], ph:inp.placeholder, list:kids.slice(0,-1).map(k=>k.textContent), scroll:document.documentElement.scrollWidth<=innerWidth};
          setCfKind('etc'); out.etc=[...box.querySelectorAll('button')].map(b=>b.textContent); out.etcTops=[...new Set([...box.children].map(k=>Math.round(k.getBoundingClientRect().top)))].length;
          setCfKind('show'); inp.value; const i2=document.getElementById('cf-icon-own'); i2.value='🦄'; i2.dispatchEvent(new Event('input')); out.own=_cfIcon; out.onLeft=box.querySelectorAll('button.on').length; return out}""")
        if isinstance(ic, dict):
            await es(pg, "async()=>{await openCustomForm(todayStr); setCfKind('show'); document.getElementById('cf-icons').closest('.form-row').scrollIntoView({block:'center'})}")
            await pg.wait_for_timeout(500)
            r = await es(pg, "(()=>{const b=document.getElementById('cf-icons').closest('.form-row').getBoundingClientRect(); return [b.top,b.height]})()")
            await pg.screenshot(path=os.path.join(sd, f'icons_{wd}.png'), clip={'x': 0, 'y': max(0, r[0] - 6), 'width': wd, 'height': r[1] + 12})
        check(f"[12/5c 4] 아이콘 줄 {wd}px: 7개 + '＋' 직접 칸(버튼과 같은 크기) 한 줄, 🌙·🏥 없음, 넘치지 않음, 직접 넣으면 고름",
              isinstance(ic, dict) and ic['n'] == 7 and ic['tops'] == 1 and ic['etcTops'] == 1 and ic['right'] <= ic['boxR'] + 1 and ic['w'][0] == ic['w'][1] and ic['w'][2] == ic['w'][3]
              and ic['ph'] == '＋' and '🌙' not in ic['list'] and '🏥' not in ic['etc'] and len(ic['etc']) == 7 and ic['own'] == '🦄' and ic['onLeft'] == 0 and ic['scroll'], ic)
        await es(pg, "closeCustomForm()")
    await pg.set_viewport_size({'width': 390, 'height': 900})
    # 5. 출연 끝 쉼표 — 저장할 때 다듬고, 옛 일정도 보여 줄 때 다듬는다
    ct = await es(pg, """async()=>{const $=id=>document.getElementById(id), ds=todayStr;
      await openCustomForm(ds); setCfKind('show'); $('cf-name').value='쉼표 공연'; $('cf-time').value='23:50'; $('cf-cast').value='이한솔, 홍승안, '; await saveCustomEvent();
      const saved=getCustom().find(e=>e.name==='쉼표 공연').cast;
      const L=getCustom(); L.push({id:5301,kind:'show',date:ds,time:'23:55',name:'옛 쉼표 공연',cast:'이한솔, 홍승안, ',color:COLOR_PALETTE[0],photoIds:[]}); saveCustom(L);
      await openDay(ds); await new Promise(r=>setTimeout(r,300));
      const line=n=>[...document.querySelectorAll('#sheet-content .session-row')].find(x=>x.textContent.includes(n))?.querySelector('.session-cast')?.textContent;
      const row=[...document.querySelectorAll('#sheet-content .session-row')].find(x=>x.textContent.includes('옛 쉼표 공연')); row&&row.scrollIntoView({block:'center'});
      return {saved, now:line('쉼표 공연'), old:line('옛 쉼표 공연')}}""")
    check("[12/5c 5] 출연 '이한솔, 홍승안, ' — 저장은 '이한솔, 홍승안', 날짜 창은 '이한솔 · 홍승안'(옛 일정도, 끝 점 없음)",
          isinstance(ct, dict) and ct['saved'] == '이한솔, 홍승안' and ct['now'] == '이한솔 · 홍승안' and ct['old'] == '이한솔 · 홍승안', ct)
    await pg.wait_for_timeout(200); await pg.screenshot(path=os.path.join(sd, 'cast_line_390.png'))
    check('[12/5c] 검사 중 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()


# ── 12/5 이벤트 창: 회차마다 다른 같은 이벤트 — 공통 문장은 위에 한 번, 다른 부분은 그 회차 줄에 (고정 데이터, 실제 작품 안 씀) ──
async def evsplit1205(b):
    pg, errs = await page(b)
    SH = '플래시 없이 사진·동영상 촬영 가능'
    u = await es(pg, """(SH)=>{const L=ds=>ds.map(d=>({description:d})), r=(ds)=>{const x=evSplitDesc(L(ds)); return x&&[x.head, ...ds.map(x.mid)]};
      return {
        sachun: r(['M10. 슬픈 거짓말 ('+SH+')','M11. 네가 날 원할 때 ('+SH+')','M2. 나는 떠나네 ('+SH+')']),
        nested: r(['M13 그래도 돼 (커튼콜 뒤 회차별 넘버로 스페셜 커튼콜, 촬영 가능(플래시·삼각대 불가))','M1 안부 (커튼콜 뒤 회차별 넘버로 스페셜 커튼콜, 촬영 가능(플래시·삼각대 불가))']),
        scene: r(['밤 하늘에 묻는다 (본 공연 종료 후 스페셜 커튼콜 무대. 재입장 불가.)','절반은 신, 절반은 인간 (본 공연 종료 후 스페셜 커튼콜 무대. 재입장 불가.)']),
        numsOnly: r(['M4. 이름이 필요해','M13. 우리만의 이상촌']),
        plain: r(['에필로그 종료 후 배우 인사 시작 시점부터 촬영 가능','해당 기간 커튼콜 촬영 가능']),
        midword: r(['배우 막공 · 커튼콜부터 플래시를 사용하지 않는 사진 및 영상 촬영 가능','총 막공 · 커튼콜부터 플래시를 사용하지 않는 사진 및 영상 촬영 가능']),
        prefix: r(['유료 1매당 1개, 이 회차 책갈피: 공범이 된 목격자 (총 3종), 매표소에서 수령','유료 1매당 1개, 이 회차 책갈피: 심폐소생일지 (총 3종), 매표소에서 수령']),
      }}""", SH)
    ok = isinstance(u, dict)
    check("[12/5 evsplit] 앞 공통 없이 뒤 '(공통)'만 — 머리 '회차마다 넘버가 다름(아래) · 공통', 줄엔 넘버만",
          ok and u['sachun'] == ['회차마다 넘버가 다름(아래) · ' + SH, 'M10. 슬픈 거짓말', 'M11. 네가 날 원할 때', 'M2. 나는 떠나네'], u if not ok else u['sachun'])
    check("[12/5 evsplit] 공통 문장 안에 괄호가 또 있어도 끝 괄호 덩어리 통째로 공통",
          ok and u['nested'] == ['회차마다 넘버가 다름(아래) · 커튼콜 뒤 회차별 넘버로 스페셜 커튼콜, 촬영 가능(플래시·삼각대 불가)', 'M13 그래도 돼', 'M1 안부'], u if not ok else u['nested'])
    check("[12/5 evsplit] 넘버 번호 없는 곡 이름이면 '회차마다 다름(아래)', 곡 이름 속 쉼표 그대로",
          ok and u['scene'] == ['회차마다 다름(아래) · 본 공연 종료 후 스페셜 커튼콜 무대. 재입장 불가.', '밤 하늘에 묻는다', '절반은 신, 절반은 인간'], u if not ok else u['scene'])
    check("[12/5 evsplit] 공통 없이 넘버만 적힌 줄들도 회차 줄로, 넘버 아닌 다른 문장끼리는 나누지 않음(null)",
          ok and u['numsOnly'] == ['회차마다 넘버가 다름(아래)', 'M4. 이름이 필요해', 'M13. 우리만의 이상촌'] and u['plain'] is None, u if not ok else [u['numsOnly'], u['plain']])
    check("[12/5 evsplit] 낱말 중간('배우 막공'/'총 막공')에서 자르지 않음(null), 하트비트 앞 공통 꼴은 그대로",
          ok and u['midword'] is None and u['prefix'] == ['유료 1매당 1개, 이 회차 책갈피: 회차마다 다름(아래) (총 3종), 매표소에서 수령', '공범이 된 목격자', '심폐소생일지'],
          u if not ok else [u['midword'], u['prefix']])
    # 창: 가짜 작품·회차 3개(오늘 뒤), 공지 원문 2개, 회차 하나는 '<b>' 가 든 넘버(그대로 글자로)
    sh = await es(pg, """(SH)=>{const d=n=>{const t=new Date(todayStr+'T00:00:00'); t.setDate(t.getDate()+n); return localYmd(t)};
      const id='t_evsplit', w={id, name:'나눔극', icon:'', color:'#888'};
      _catalogRows[id]=[{date:d(1),time:'15:00',cast1:'가배우'},{date:d(1),time:'19:00',cast1:'나배우'},{date:d(2),time:'14:00',cast1:'다배우'}];
      const ev=(ds,t,m,url)=>({name:'스페셜 커튼콜 데이',startDate:ds,endDate:ds,times:[t],description:m+' ('+SH+')',url});
      const U1='https://x.com/a/status/1', U2='https://x.com/a/status/2';
      _evGroups=[{w,name:'스페셜 커튼콜 데이',list:[ev(d(1),'15:00','M10. 슬픈 거짓말',U1),ev(d(1),'19:00','M11. <b>네가</b>',U1),ev(d(2),'14:00','M2. 나는 떠나네',U2)]}];
      openEvGroup(0);
      const B=document.getElementById('ev-sheet-body'), q=s=>[...B.querySelectorAll(s)];
      const r={items:q('.ev-item').length, head:q('.ev-item-desc').map(x=>x.textContent), links:q('.ev-link').map(a=>[a.textContent.trim(),a.getAttribute('href')]),
        notes:q('.ev-sess').map(x=>(x.querySelector('.ev-sess-note')||{}).textContent||''), bold:!!B.querySelector('.ev-sess-note b')};
      return r}""", SH)
    ok = isinstance(sh, dict)
    check("[12/5 evsplit] 창: 설명 덩어리 하나(머리 '회차마다 넘버가 다름(아래) · 공통'), 회차 줄마다 그 회차 넘버",
          ok and sh['items'] == 1 and sh['head'] == ['회차마다 넘버가 다름(아래) · ' + SH]
          and sh['notes'] == ['M10. 슬픈 거짓말', 'M11. <b>네가</b>', 'M2. 나는 떠나네'] and not sh['bold'], sh)
    check("[12/5 evsplit] 창: 공지 원문이 둘이면 머리에 링크 둘(원문 1·원문 2), 덩어리는 하나",
          ok and [x[1] for x in sh['links']] == ['https://x.com/a/status/1', 'https://x.com/a/status/2'] and [x[0] for x in sh['links']] == ['원문 1 ↗', '원문 2 ↗'], sh)
    await pg.wait_for_timeout(200); await pg.screenshot(path=os.path.join(OUT, 'evsplit_1205.png'))
    await es(pg, "closeEvSheet()")
    check('[12/5 evsplit] 검사 중 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()


# ── 12/5 출시 전 리뷰 2차 A (fix1205d) ──
# 1 이끼숲 막공 times(12/12 15:00 빼기) · 3 출연 이름 안 끊김(castNW)·창 제목 keep-all · 4 회차 자세히 '총 n회' 앞으로 회차부터
# 5 '회차마다 다름(아래)' 한 문구 · 6 관람 메모 줄바꿈·메모 창 제목 회차 · 7 날짜 찾기 받는 중엔 '불러오는 중…'
IKKI_EVENTS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'ikkisup2026', 'events.json')
IKKI_MAKGONG = [   # 앱 저장소가 없을 때 — ikkisup2026/events.json 의 고친 막공 두 줄
    {'name': '막공', 'startDate': '2026-12-12', 'endDate': '2026-12-12', 'times': ['19:00'], 'color': '#E0605A', 'description': '전체 막공'},
    {'name': '막공', 'startDate': '2026-12-13', 'endDate': '2026-12-13', 'times': ['14:00', '18:00'], 'color': '#E0605A', 'description': '전체 막공'}]


async def fix1205d(b):
    pg, errs = await page(b)
    await pg.set_viewport_size({'width': 360, 'height': 780})
    # 1. 이끼숲 막공 — 앱 events.json 을 페이지 데이터로 넣고 회차마다 붙는지
    try: ev = json.load(open(IKKI_EVENTS, encoding='utf-8'))
    except Exception: ev = IKKI_MAKGONG
    mk = await es(pg, """(ev)=>{_catalogEvents['app_ikkisup']=ev; const w={id:'app_ikkisup'};
      const at=(ds,t)=>eventsOf(w).filter(e=>evAt(e,ds,t)).map(e=>e.name);
      return {'12/12 15:00':at('2026-12-12','15:00'),'12/12 19:00':at('2026-12-12','19:00'),'12/13 14:00':at('2026-12-13','14:00'),'12/13 18:00':at('2026-12-13','18:00')}}""", ev)
    check("[12/5d 1] 이끼숲 '막공'은 12/12 19:00·12/13 14:00·18:00 에만 — 12/12 15:00 엔 없음",
          isinstance(mk, dict) and '막공' not in mk['12/12 15:00'] and all('막공' in mk[k] for k in ('12/12 19:00', '12/13 14:00', '12/13 18:00')), mk)
    # 7. 날짜 찾기 — 공연 정보를 받는 중이면 수 대신 '불러오는 중…', 다 받으면 수
    ld = await es(pg, """(()=>{const real=_catalogLoading; showSearch(); _catalogLoading=new Promise(()=>{});
      const q=document.getElementById('srch-q'); q.value='12/12'; renderSearch(); const t1=document.getElementById('srch-results').innerText;
      _catalogLoading=real; renderSearch(); const t2=document.getElementById('srch-results').innerText; return {t1,t2}})()""")
    check("[12/5d 7] 날짜 찾기: 받는 중엔 '불러오는 중…'(수 없음), 다 받으면 '공연 n'",
          isinstance(ld, dict) and '불러오는 중…' in ld['t1'] and '공연 ' not in ld['t1'] and '공연 ' in ld['t2'] and '불러오는 중' not in ld['t2'], ld)
    # 3. 날짜 찾기 줄 — 이름마다 .cn, 가운뎃점은 앞 이름에(줄 첫머리 '·' 없음)
    CN = """(sel)=>{const rows=[...document.querySelectorAll(sel)].filter(r=>r.textContent.includes('·'));
      return {rows:rows.length, noCn:rows.filter(r=>!r.querySelector('.cn')).length,
        lead:rows.flatMap(r=>[...r.querySelectorAll('.cn')]).filter(c=>c.textContent.trim().startsWith('·')).length,
        loose:rows.filter(r=>[...r.childNodes].some(n=>n.nodeType===3&&n.textContent.includes('·'))).length}}"""
    d3 = await es(pg, CN, '#srch-results .srch-row .srch-sub')
    check('[12/5d 3] 날짜 찾기 줄: 출연 이름마다 묶음(.cn), 줄 첫머리 · 없음',
          isinstance(d3, dict) and d3['rows'] > 0 and d3['noCn'] == 0 and d3['lead'] == 0 and d3['loose'] == 0, d3)
    await es(pg, "closeSearch()")
    # 3. 이벤트 창 회차 줄 + 창 제목
    g3 = await es(pg, """(()=>{const ws=catalog('all').works; for (const w of ws) { const evs=eventsOf(w).filter(e=>e.name&&(e.endDate||e.startDate)>=todayStr);
        for (const e of evs) { const list=evs.filter(x=>x.name===e.name); const rows=rowsOf(w).filter(s=>s.date>=todayStr&&list.some(x=>evAt(x,s.date,s.time)));
          if (rows.length>=2 && rows.some(s=>getActorFields(s).filter(k=>s[k]).length>=3)) { _evGroups=[{w,name:e.name,list}]; openEvGroup(0); return w.id+' '+e.name } } } return null})()""")
    e3 = await es(pg, CN, '#ev-sheet-body .ev-sess-cast')
    tt = await es(pg, "(()=>{const c=getComputedStyle(document.getElementById('ev-sheet-title')); return [c.wordBreak, c.overflowWrap]})()")
    check('[12/5d 3] 이벤트 창 회차 줄: 출연 이름마다 묶음(.cn), 줄 첫머리 · 없음',
          isinstance(e3, dict) and e3['rows'] > 0 and e3['noCn'] == 0 and e3['lead'] == 0 and e3['loose'] == 0, [g3, e3])
    check('[12/5d 3] 창 제목(.custom-title): word-break keep-all · overflow-wrap anywhere', tt == ['keep-all', 'anywhere'], tt)
    await es(pg, "closeEvSheet()")
    # 3. 정보만 탭 페이지 회차 줄
    wid = await es(pg, "(()=>(catalog('all').works.find(w=>w.kind==='data'&&rowsOf(w).filter(s=>s.date>=todayStr&&s.time&&getActorFields(s).filter(k=>s[k]).length>=3).length>=3)||{}).id||null)()")   # 정보만 작품
    await es(pg, "id=>heartWork(id)", wid); await settle(pg, 2500)
    await es(pg, "id=>switchView(id)", wid); await settle(pg, 1500)
    x3 = await es(pg, CN, '.extra-page .ml-c')
    check('[12/5d 3] 정보만 탭 페이지 회차 줄: 출연 이름마다 묶음(.cn)',
          isinstance(x3, dict) and x3['rows'] > 0 and x3['noCn'] == 0 and x3['lead'] == 0 and x3['loose'] == 0, [wid, x3])
    await es(pg, "switchView('cal')"); await pg.wait_for_timeout(300)
    # 4. 회차 자세히 '총 n회' — 앞으로 회차부터, 총 수는 그대로, 지난 건 끝에
    aw = await es(pg, """(()=>{const d=n=>{const t=new Date(todayStr+'T00:00:00'); t.setDate(t.getDate()+n); return localYmd(t)}, md=s=>s.slice(5).replace('-','/');
      const ev=(n,t)=>({name:'막공 무대인사',startDate:d(n),endDate:d(n),times:t}); const w={id:'t_allwhen'};
      _catalogEvents['t_allwhen']=[ev(-9,['14:00']),ev(-3,['19:00']),ev(2,['14:00','18:00']),ev(5,['19:00'])];
      const mix=evAllWhen(w,_catalogEvents['t_allwhen'][0]);
      _catalogEvents['t_allwhen']=[ev(-9,['14:00']),ev(-3,['19:00'])]; const old=evAllWhen(w,_catalogEvents['t_allwhen'][0]);
      return {mix, old, want:'총 5회 · '+md(d(2))+' 14:00·18:00 · '+md(d(5))+' 19:00 · 지난 2회', wantOld:'총 2회 · '+md(d(-9))+' 14:00 · '+md(d(-3))+' 19:00'}})()""")
    check("[12/5d 4] 회차 자세히 '총 n회 · …': 앞으로 회차부터, 지난 회차는 끝에 '지난 n회', 다 지났으면 처음부터",
          isinstance(aw, dict) and aw['mix'] == aw['want'] and aw['old'] == aw['wantOld'], aw)
    # 5. '회차마다 다름(아래)' 한 가지 — 앞 공통 꼴도
    sp = await es(pg, """(()=>{const L=ds=>ds.map(d=>({description:d})), r=ds=>{const x=evSplitDesc(L(ds)); return x&&x.head};
      return [r(['유료 1매당 1개, 이 회차 책갈피: 공범이 된 목격자 (총 3종), 매표소에서 수령','유료 1매당 1개, 이 회차 책갈피: 심폐소생일지 (총 3종), 매표소에서 수령']),
        r(['M10. 슬픈 거짓말 (플래시 없이 사진·동영상 촬영 가능)','M11. 네가 날 원할 때 (플래시 없이 사진·동영상 촬영 가능)']),
        r(['배우 100회 기념 (공연 종료 후 스페셜 무대인사, 중간 입장 불가)','배우 200회 기념 (공연 종료 후 스페셜 무대인사, 중간 입장 불가)'])]})()""")
    check("[12/5d 5] 회차마다 다른 부분 머리 문구: '회차마다 다름(아래)' / 넘버면 '회차마다 넘버가 다름(아래)' 한 가지('다름 (아래)' 없음)",
          isinstance(sp, list) and sp[0] == '유료 1매당 1개, 이 회차 책갈피: 회차마다 다름(아래) (총 3종), 매표소에서 수령'
          and sp[1].startswith('회차마다 넘버가 다름(아래) · ') and sp[2].startswith('회차마다 다름(아래) · ') and not any('다름 (아래)' in (x or '') for x in sp), sp)
    # 6. 관람 메모 — 날짜 창에서 줄바꿈 그대로, 메모 창 제목에 회차
    nm = await es(pg, """async(id)=>{const w=catalog('all').works.find(w=>w.id===id), s=rowsOf(w).find(s=>s.date>=todayStr&&s.time);
      const n=getNotes(); n[noteKeyFor(w.id,s.date,s)]={memo:'첫째 줄\\n둘째 줄', photoIds:[]}; saveNotes(n);
      await openDay(s.date); await new Promise(r=>setTimeout(r,400));
      const p=[...document.querySelectorAll('#ov-detail .ds-memo p')].find(p=>p.textContent.includes('첫째 줄')); if(!p) return 'no memo';
      const ws=getComputedStyle(p).whiteSpace, lines=Math.round(p.getBoundingClientRect().height/parseFloat(getComputedStyle(p).lineHeight));
      p.closest('.ds-memo').click(); await new Promise(r=>setTimeout(r,400));
      const title=document.getElementById('note-form-title').textContent; closeNoteForm(); closeOverlays();
      return {ws, lines, title, want: w.name+' · '+mdDow(s.date)+' '+s.time+' 메모'}}""", wid)
    check('[12/5d 6] 관람 메모: 날짜 창에서 줄바꿈 그대로(두 줄)', isinstance(nm, dict) and nm['ws'] in ('pre-line', 'pre-wrap') and nm['lines'] == 2, nm)
    check("[12/5d 6] 메모 창 제목에 회차 — '작품 · MM/DD(요) HH:MM 메모'",
          isinstance(nm, dict) and nm['title'] == nm['want'] and re.search(r' · \d\d/\d\d\(.\) \d\d:\d\d 메모$', nm['title']), nm)
    await pg.wait_for_timeout(200); await pg.screenshot(path=os.path.join(OUT, 'fix1205d.png'))
    check('[12/5d] 검사 중 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()


# ── 12/6 사전 공개 2차 리뷰 B4~B8·B10·B11 ──
# B4 회차 자세히·이벤트 창 '+ 예매 기록'(새 표) · B5 좌석표에 없는 자리는 적은 그대로 · B6 찾기에 내 일정(이름·날짜) ·
# B7 회차 자세히에 관람 메모 · B8 이벤트 찾기는 이름만·목록은 전체 이름 · B10 날짜 꼴 · B11 빈 상태·'종일'·✕·내 일정 폼 머리
HAT = "({id:'show_hatshepsut2026',name:'하트셉수트',icon:'🌙',color:'#d08a2e',kind:'data',scheduleUrl:SITE+'/shows/hatshepsut2026.json',appUrl:'',recordsKey:HUB_NS+'rec_hatshepsut2026'})"


async def fix1206(b):
    pg, errs = await page(b)
    await pg.set_viewport_size({'width': 360, 'height': 780})
    W = 'show_hatshepsut2026'
    # 하트셉수트를 달력에 넣고 앞으로 회차 셋에 표: ① 예매 ② 미정 ③ 양도만
    await es(pg, f"localStorage.setItem(HUB_NS+'apps', JSON.stringify([{HAT}]))")
    await pg.reload(); await settle(pg, 3000); await es(pg, "ensureCatalog()"); await settle(pg, 2500)
    S = await es(pg, f"""(()=>{{const ss=(schedules['{W}']||[]).filter(s=>s.date>todayStr&&s.time).sort((a,b)=>(a.date+a.time).localeCompare(b.date+b.time));
      const pick=[...new Set(ss.map(s=>s.date))].slice(0,3).map(d=>ss.find(s=>s.date===d));   // 서로 다른 날 셋
      return pick.map(s=>s&&({{ds:s.date,time:s.time}}))}})()""")
    if not isinstance(S, list) or len(S) < 3 or not all(S):
        check('[12/6] 준비: 하트셉수트 앞으로 회차 셋', False, S); await pg.context.close(); return
    await es(pg, f"""(S)=>localStorage.setItem(HUB_NS+'rec_hatshepsut2026', JSON.stringify([
        {{id:'h1',date:S[0].ds,time:S[0].time,show:'하트셉수트',seatZone:'B',seatNumber:1,status:''}},
        {{id:'h2',date:S[1].ds,time:S[1].time,show:'하트셉수트',seatZone:'C',seatNumber:2,status:'',tentative:true}},
        {{id:'h3',date:S[2].ds,time:S[2].time,show:'하트셉수트',seatZone:'D',seatNumber:3,status:'양도',transferTo:'친구'}}]))""", S)
    # ── B4 회차 자세히 아래 버튼 ──
    b4 = await es(pg, f"""async(S)=>{{openEvSess('{W}',S[0].ds,S[0].time,'',-1);
      const btns=[...document.querySelectorAll('#ev-sheet-body .ev-foot .ev-btn')].map(x=>x.textContent.trim());
      const add=[...document.querySelectorAll('#ev-sheet-body .ev-foot .ev-btn')].find(x=>x.textContent.trim()==='+ 예매 기록'); if(!add) return {{btns}};
      add.click(); await new Promise(r=>setTimeout(r,400));
      const open=document.getElementById('ov-extra-rec').classList.contains('open'), rid=_xr&&_xr.rid, title=document.getElementById('xr-title').textContent;
      document.getElementById('xr-zone').value='E'; document.getElementById('xr-num').value='5'; await saveExtraRec(); await new Promise(r=>setTimeout(r,300));
      const n=(getAttended()[S[0].ds]||[]).filter(r=>r.appId==='{W}'&&r.time===S[0].time).length;
      openEvSess('{W}',S[0].ds,S[0].time,'',-1); const rows=document.querySelectorAll('#ev-sheet-body .tk-row').length; closeEvSheet();
      const keep=todayStr; todayStr='2099-01-01'; openEvSess('{W}',S[0].ds,S[0].time,'',-1);
      const past=[...document.querySelectorAll('#ev-sheet-body .ev-foot .ev-btn')].map(x=>x.textContent.trim()); todayStr=keep; closeEvSheet();
      return {{btns, open, rid, title, n, rows, past}}}}""", S)
    check("[12/6 B4] 회차 자세히: 표가 있어도 아래 버튼은 '+ 예매 기록'('수정' 없음) → 새 표 창(rid 없음·'예매 기록') → 저장하면 그 회차 둘째 표",
          isinstance(b4, dict) and '+ 예매 기록' in b4['btns'] and '수정' not in b4['btns'] and b4['open'] and b4['rid'] is None
          and b4['title'] == '예매 기록' and b4['n'] == 2 and b4['rows'] == 2, b4)
    check("[12/6 B4] 회차 자세히: 지난 회차면 '+ 관람 기록'", isinstance(b4, dict) and '+ 관람 기록' in b4.get('past', []), b4)
    # ── B4 이벤트 창 회차 줄 ──
    g4 = await es(pg, f"""(S)=>{{const w=catalog('all').works.find(x=>x.id==='{W}');
      const list=S.map(x=>({{name:'가짜 이벤트',startDate:x.ds,endDate:x.ds,times:[x.time]}}));
      _evGroups=[{{w,name:'가짜 이벤트',list}}]; openEvGroup(0);
      const rows=[...document.querySelectorAll('#ev-sheet-body .ev-sess')].map(r=>{{const m=[...r.querySelectorAll('.ev-sess-when .ml-mark')];
        return [r.querySelector('.ev-sess-when').firstChild.textContent.trim(), m.map(x=>x.className.replace('ml-mark','').trim()+':'+x.textContent.trim()).join(','), r.querySelector('.ev-btn').textContent.trim()]}});
      const mk=document.querySelector('#ev-sheet-body .ev-sess-when .ml-mark'), wr=document.querySelector('#ev-sheet-body .ev-sess-when');
      const below=mk&&wr? mk.getBoundingClientRect().top>=wr.firstChild.parentNode.getBoundingClientRect().top+10 : null;
      closeEvSheet(); return {{rows, below, want:S.map(x=>mdDow(x.ds)+' '+x.time)}}}}""", S)
    ok = isinstance(g4, dict) and len(g4['rows']) == 3 and [r[0] for r in g4['rows']] == g4['want'] \
        and g4['rows'][0][1] == 'book:예매 2' and g4['rows'][1][1] == 'tent:미정' and g4['rows'][2][1] == 'sold:양도' \
        and all(r[2] == '+ 예매 기록' for r in g4['rows']) and g4['below'] is True
    check("[12/6 B4] 이벤트 창 회차 줄: 버튼은 늘 '+ 예매 기록', 시각 아래 ● 예매 / ○ 미정 / 회색 ○ 양도", ok, g4)
    # ── B7 회차 자세히 관람 메모 ──
    b7 = await es(pg, f"""async(S)=>{{const k=noteKeyFor('{W}',S[1].ds,{{time:S[1].time}}), n=getNotes(); n[k]={{memo:'첫째 줄\\n둘째 줄',photoIds:['zz1','zz2']}}; saveNotes(n);
      const n2=getNotes(); delete n2[noteKeyFor('{W}',S[2].ds,{{time:S[2].time}})]; saveNotes(n2);
      closeOverlays(); openEvSess('{W}',S[1].ds,S[1].time,'',-1);
      const m=document.querySelector('#ev-sheet-body .ev-memo'); if(!m) return 'no memo';
      const p=m.querySelector('p'), ws=getComputedStyle(p).whiteSpace, lines=Math.round(p.getBoundingClientRect().height/parseFloat(getComputedStyle(p).lineHeight));
      const ph=m.querySelectorAll('.ds-ph').length, afterRec=!!m.closest('.ev-rec')&&!!m.closest('.ev-rec').querySelector('.tk-row');
      m.click(); await new Promise(r=>setTimeout(r,400));
      const noteOpen=document.getElementById('ov-note').classList.contains('open'), evShut=!document.getElementById('ov-ev').classList.contains('open');
      closeNoteForm(); await new Promise(r=>setTimeout(r,200));
      const back=document.getElementById('ov-ev').classList.contains('open') && document.getElementById('ev-sheet-title').textContent.includes(mdDow(S[1].ds));
      openEvSess('{W}',S[2].ds,S[2].time,'',-1); const none=!document.querySelector('#ev-sheet-body .ev-memo'); closeEvSheet();
      // 저장 — 메모만(사진 없이) 고치면 회차 자세히로 돌아와 바뀐 글, 날짜 창은 안 열림
      const n3=getNotes(); n3[k]={{memo:'고치기 전',photoIds:[]}}; saveNotes(n3);
      openEvSess('{W}',S[1].ds,S[1].time,'',-1); document.querySelector('#ev-sheet-body .ev-memo').click(); await new Promise(r=>setTimeout(r,400));
      document.getElementById('note-memo-input').value='고친 메모'; await saveNoteForm(); await new Promise(r=>setTimeout(r,400));
      const saved=document.getElementById('ov-ev').classList.contains('open') && (document.querySelector('#ev-sheet-body .ev-memo p')||{{}}).textContent==='고친 메모';
      const day=document.getElementById('ov-detail').classList.contains('open'); closeEvSheet();
      return {{ws, lines, ph, afterRec, noteOpen, evShut, back, none, saved, day}}}}""", S)
    check("[12/6 B7] 회차 자세히: '내 기록' 줄 아래 관람 메모(줄바꿈 그대로 두 줄)·사진 썸네일 2장(12/6e — '사진 n장' 대신), 메모 없으면 없음",
          isinstance(b7, dict) and b7['lines'] == 2 and b7['ws'] in ('pre-line', 'pre-wrap') and b7['ph'] == 2 and b7['afterRec'] and b7['none'], b7)
    check('[12/6 B7] 메모 누르면 메모 창, 닫으면 회차 자세히로 / 저장하면 바뀐 메모로 회차 자세히(날짜 창 안 열림)',
          isinstance(b7, dict) and b7['noteOpen'] and b7['evShut'] and b7['back'] and b7['saved'] and not b7['day'], b7)
    # ── B5 좌석표에 없는 자리 ──
    b5 = await es(pg, """async()=>{await loadSeatPlans(); await ensureCatalog(); const a=allPresets().find(p=>p.id==='app_ikkisup'); const plan=_seatPlans['app_ikkisup'];
      if(!a||!plan) return 'no ikkisup plan'; const rows=(schedules[a.id]&&schedules[a.id].length?schedules[a.id]:_catalogRows[a.id])||[];
      const s=rows.find(s=>s.date>todayStr); if(!s) return 'no sess'; const k=recKeyOf(a.id), keep=localStorage.getItem(k);
      const put=async(z,n)=>{openExtraRec(s.date,s.time||'','app_ikkisup','','new'); document.getElementById('xr-zone').value=z; document.getElementById('xr-num').value=n; await xrSave(); closeExtraRec();
        const r=JSON.parse(localStorage.getItem(k)).slice(-1)[0]; return [r.seatFloor, r.seatZone, r.seatNumber, r.memo||'', fmtSeatRaw(r), r.id]};
      const bad=await put('2층 Z','3');
      const fl=plan[0], row=Object.keys(fl.rows)[0], good=await put(row,'1');
      // 다시 열어 안 고치고 저장해도 그대로
      openExtraRec(s.date,s.time||'','app_ikkisup','',bad[5]); const shown=[_xr.floors?_xr.floor:null, document.getElementById('xr-zone').value]; await xrSave(); closeExtraRec();
      const again=JSON.parse(localStorage.getItem(k)).find(r=>r.id===bad[5]);
      if(keep) localStorage.setItem(k,keep); else localStorage.removeItem(k);
      return {bad:bad.slice(0,5), good:good.slice(0,4), want:[plan.length===1?fl.name:null, row, 1, ''], shown, again:[again.seatFloor,again.seatZone,again.seatNumber,again.memo||'']}}""")
    check("[12/6 B5] 좌석표에 없는 자리('2층 Z' 3)는 적은 그대로 층·열·번, 메모로 안 옮김 — 다시 열어 저장해도 그대로",
          isinstance(b5, dict) and b5['bad'] == ['2층', 'Z', 3, '', '2층 Z열 3번'] and b5['shown'] in (['2층', 'Z'], [None, '2층 Z']) and b5['again'] == ['2층', 'Z', 3, ''], b5)
    check('[12/6 B5] 좌석표에 있는 자리는 예전처럼 좌석표 층·열로',
          isinstance(b5, dict) and b5['good'][1:] == b5['want'][1:] and (b5['want'][0] is None or b5['good'][0] == b5['want'][0]), b5)
    # ── B6 찾기에 내 일정 ──
    D = await es(pg, "(()=>{const t=new Date(todayStr+'T00:00:00'); const f=n=>{const d=new Date(t); d.setDate(d.getDate()+n); return localYmd(d)}; return [f(20),f(21),f(22),f(-30)]})()")
    await es(pg, """(D)=>localStorage.setItem(CUSTOM_KEY, JSON.stringify([
        {id:901,kind:'show',name:'레드북테스트',date:D[0],time:'',place:'샤롯데씨어터'},
        {id:902,kind:'show',name:'레드북테스트',date:D[1],time:'19:00',tentative:true},
        {id:903,kind:'show',name:'레드북테스트',date:D[3],time:'14:00'},
        {id:904,kind:'show',name:'양도테스트',date:D[0],time:'19:30',transferred:true,transferTo:'친구'},
        {id:905,kind:'etc',name:'출장테스트',icon:'✈️',date:D[0],endDate:D[2],time:''},
        {id:906,kind:'etc',name:'저녁약속',icon:'🍽️',date:D[0],time:'23:50'}]))""", D)
    RD = """(()=>[...document.querySelectorAll('#srch-results .srch-row')].map(r=>({cu:r.classList.contains('srch-cu'), t:[...r.querySelectorAll('.srch-dt > span:not(.ml-mk)')].map(x=>x.textContent.trim()),
        n:(r.querySelector('.srch-name')||{}).textContent.trim(), mk:[...r.querySelectorAll('.ml-mark')].map(x=>x.className.replace('ml-mark','').trim()+':'+x.textContent.trim()).join(','),
        tag:!!r.querySelector('.srch-cu-tag'), past:r.classList.contains('past')})))()"""
    await es(pg, "showSearch()"); await settle(pg, 1500)
    async def q(t):
        await pg.fill('#srch-q', t); await es(pg, "renderSearch()"); await pg.wait_for_timeout(200)
        return await es(pg, RD)
    n1 = await q('레드북테스트')
    sec = await es(pg, "[...document.querySelectorAll('#srch-results .flt-sec')].map(x=>x.textContent.trim())")
    want = await es(pg, "D=>[mdDow(D[0]), mdDow(D[1]), mdDow(D[3])]", D)
    ok = isinstance(n1, list) and len(n1) == 3 and all(r['cu'] for r in n1) and [r['t'][0] for r in n1] == want \
        and n1[0]['t'][1] == '종일' and n1[1]['t'][1] == '19:00' and n1[0]['mk'] == 'book:예매' and n1[1]['mk'] == 'tent:미정' \
        and '레드북테스트' in n1[0]['n'] and n1[2]['past'] and not n1[0]['past'] and '내 일정' in (sec or [])
    check("[12/6 B6] 이름 찾기: '내 일정' 칸 — 날짜 MM/DD(요)·시각(없으면 종일)·아이콘 이름·● 예매/○ 미정, 다가오는 것 먼저·지난 것 흐리게", ok, [sec, n1])
    tap = await es(pg, """async()=>{document.querySelector('#srch-results .srch-cu').click(); await new Promise(r=>setTimeout(r,500));
      const r=[document.getElementById('ov-custom').classList.contains('open'), _customEditId, document.getElementById('custom-form-title').textContent]; closeCustomForm(); return r}""")
    check('[12/6 B6] 내 일정 줄 누르면 그 일정 고치기 폼', tap == [True, 901, '내 일정 수정'], tap)
    n2 = await q('양도테스트')
    check('[12/6 B6] 이름 찾기: 양도한 공연도 회색 ○ 양도로 나옴', isinstance(n2, list) and len(n2) == 1 and n2[0]['mk'] == 'sold:양도', n2)
    d0 = await q(D[0][5:7].lstrip('0') + '/' + D[0][8:].lstrip('0'))
    cu0 = [r for r in d0] if isinstance(d0, list) else []
    names = [r['n'] for r in cu0 if r['cu']]
    times = [r['t'][0] for r in cu0]
    srt = [('' if t == '종일' else t) for t in times]
    ok = isinstance(d0, list) and any('레드북테스트' in n for n in names) and any('출장테스트' in n for n in names) and any('저녁약속' in n for n in names) \
        and any('양도테스트' in r['n'] and r['mk'] == 'sold:양도' for r in cu0 if r['cu']) and all(r['tag'] for r in cu0 if r['cu']) and srt == sorted(srt) \
        and any(r['cu'] and r['t'][0] == '종일' for r in cu0) and any(not r['cu'] for r in cu0)
    check("[12/6 B6] 날짜 찾기: 그날 내 일정이 허브 회차와 시각 순으로 섞임('종일' 맨 앞), 이름 뒤 '내 일정', 양도한 공연은 회색 ○ 양도(12/6 3차 9 — 예전엔 빠짐)", ok, [times, names])
    d2 = await q(D[2][5:7].lstrip('0') + '/' + D[2][8:].lstrip('0'))
    check('[12/6 B6] 날짜 찾기: 여러 날 기타 일정은 걸친 날마다(끝날에도)', isinstance(d2, list) and any(r['cu'] and '출장테스트' in r['n'] for r in d2), d2)
    # ── B8 이벤트 찾기는 이름만, 목록은 전체 이름 ──
    await pg.fill('#srch-q', '커튼콜'); await es(pg, "renderSearch()"); await pg.wait_for_timeout(200)
    b8 = await es(pg, """(()=>{const hits=_evGroups.map(g=>g.name); const viaDesc=catalog('all').works.some(w=>eventsOf(w).some(e=>e.name&&!norm(e.name).includes('커튼콜')&&norm(e.description||'').includes('커튼콜')&&(e.endDate||e.startDate)>=todayStr));
      return {n:hits.length, bad:hits.filter(n=>!norm(n).includes('커튼콜')), viaDesc}})()""")
    check("[12/6 B8] 이벤트 찾기 '커튼콜': 이름에 든 것만(설명에만 든 이벤트 없음)", isinstance(b8, dict) and b8['n'] > 0 and b8['bad'] == [], b8)
    await es(pg, "closeSearch()")
    mg = await es(pg, """(()=>{for (const w of catalog('all').works) { const s=rowsOf(w).find(s=>s.date>=todayStr&&eventsOf(w).some(e=>e.name&&evAt(e,s.date,s.time)&&evShort(e.name)!==e.name)); if(!s) continue;
        showSearch(); setMyCal('cal'); pickSearch('work',w.id); _myCalYM=s.date.slice(0,7); myCalPick(s.date);
        const row=[...document.querySelectorAll('.mycal .mg-row')].find(r=>(r.getAttribute('onclick')||'').includes("'"+s.date+"','"+(s.time||'')+"'")); const ev=row&&row.querySelector('.mg-ev');
        const full=eventsOf(w).filter(e=>e.name&&evAt(e,s.date,s.time)).map(e=>e.name).join(' · '); setMyCal(''); closeSearch(); return [w.id, ev&&ev.textContent, full]} return null})()""")
    check('[12/6 B8] 그날 상자 이벤트 줄은 전체 이름(줄임말 아님)', mg is None or (isinstance(mg, list) and mg[1] == mg[2]), mg)
    # ── B10 날짜 꼴 ──
    r10 = await es(pg, """(()=>{const y=+todayStr.slice(0,4); return [mdRange(y+'-12-22',(y+1)+'-03-14'), mdRange((y-1)+'-12-22',y+'-03-14'), mdRange(y+'-12-22',y+'-12-22')===mdDow(y+'-12-22'),
      ymdDow((y+1)+'-01-10')===(y+1)+'.'+mdDow((y+1)+'-01-10'), ymdDow(todayStr)===mdDow(todayStr)]})()""")
    y = int((await es(pg, "todayStr"))[:4])
    check("[12/6 B10] 기간 '12/22~03/14'(해 넘어도 해 없음), 지난해 시작이면 '2025.12/22~03/14', 하루는 MM/DD(요), 올해 아닌 하루는 'YYYY.MM/DD(요)'",
          r10 == ['12/22~03/14', f'{y-1}.12/22~03/14', True, True, True], r10)
    hd = await es(pg, f"""(()=>{{showSearch(); pickSearch('work','{W}'); const t=document.querySelector('.srch-card > .srch-sub').textContent; closeSearch(); return t}})()""")
    check("[12/6 B10] 작품 카드 머리 기간 'MM/DD~MM/DD'('2026-12-22 ~' 꼴 없음)", isinstance(hd, str) and re.search(r'\d\d/\d\d~\d\d/\d\d', hd) and not re.search(r'\d{4}-\d\d', hd), hd)
    await es(pg, f"switchView('{W}')"); await pg.wait_for_timeout(500)
    xp = await es(pg, "(()=>{const x=document.querySelector('.xp-info'); return x&&x.textContent})()")
    await es(pg, "switchView('cal')")
    check("[12/6 B10] 정보만 탭 머리 기간 'MM/DD~MM/DD'", isinstance(xp, str) and re.search(r'\d\d/\d\d~\d\d/\d\d', xp) and not re.search(r'\d{4}-\d\d', xp), xp)
    ml = await es(pg, """(()=>{for (const w of catalog('all').works) { showSearch(); setMyCal(''); pickSearch('work',w.id); const sm=[...document.querySelectorAll('.srch-card .ml-evl small')].map(x=>x.textContent);
        if (sm.some(t=>t.includes('~'))) { closeSearch(); return sm.slice(0,4) } } closeSearch(); return null})()""")
    check("[12/6 B10] 이벤트 기간 요약 'MM/DD~MM/DD'('–' 없음, 두 자리)", isinstance(ml, list) and all(re.fullmatch(r'\d\d/\d\d(~\d\d/\d\d)?(, \d\d/\d\d(~\d\d/\d\d)?)*', t) for t in ml), ml)
    wk = await es(pg, "(()=>{setCalView('week'); const t=document.getElementById('cal-month-label').textContent; setCalView('month'); return t})()")
    check("[12/6 B10] 주간 머리 '11/30(월) ~ 12/06(일)'", isinstance(wk, str) and re.fullmatch(r'\d\d/\d\d\(.\) ~ \d\d/\d\d\(.\)', wk), wk)
    ub = await es(pg, """(()=>{localStorage.setItem(UNDO_KEY, JSON.stringify({at:new Date(todayStr+'T09:05:00').toISOString(),keys:{},after:{}})); openSettings(); renderRestoreBox();
      const t=document.querySelector('#set-restore .rs-box').textContent; localStorage.removeItem(UNDO_KEY); renderRestoreBox(); return [t, mdDow(todayStr)+' 09:05']})()""")
    check("[12/6 B10] 되돌리기 상자 '12/06(일) 00:00'", isinstance(ub, list) and ub[0].startswith(ub[1]), ub)
    bk = os.path.join(OUT, 'fix1206_backup.json')
    at = await es(pg, "new Date(todayStr+'T10:00:00').toISOString()")
    json.dump({'app': 'mu:di', 'hub': {}, 'at': at}, open(bk, 'w', encoding='utf-8'))
    await pg.set_input_files('#restore-file', bk); await pg.wait_for_timeout(400)
    rb = await es(pg, "[(document.querySelector('#set-restore .rs-box b')||{}).textContent, mdDow(todayStr)]")
    await es(pg, "_restoreData=null; renderRestoreBox()")
    check("[12/6 B10] 복원 상자 '12/06(일) 백업'", isinstance(rb, list) and rb[0] == rb[1], rb)
    pv = await es(pg, f"""async()=>{{if (document.getElementById('set-lab').hidden) toggleLab(); openPaste();
      document.getElementById('paste-text').value=JSON.stringify([{{name:'가상 공연 하나',date:'{y+1}-01-10',time:'14:00'}},{{name:'가상 공연 둘',date:'{y}-12-20',time:'19:00'}}]); await readPaste();
      const t=[...document.querySelectorAll('.imp-item-when')].map(x=>x.textContent.trim()); toggleLab(); closeSettings(); return t}}""")
    wpv = await es(pg, f"['{y}-12-20','{y+1}-01-10'].map(d=>ymdDow(d))")
    check("[12/6 B10] 붙여넣기 미리보기 '12/20(일) 19:00' · 올해 아니면 '2027.01/10(일) 14:00'",
          isinstance(pv, list) and isinstance(wpv, list) and pv == [wpv[0] + ' 19:00', wpv[1] + ' 14:00'] and wpv[1].startswith(f'{y+1}.'), [pv, wpv])
    # ── B11 빈 상태·종일·✕·폼 머리 ──
    em = await es(pg, f"""(()=>{{const w=catalog('all').works.find(x=>x.id==='{W}'); const has=new Set(rowsOf(w).map(s=>s.date)), cu=getCustom();
      const t=new Date(todayStr+'T00:00:00'); let ds=''; for (let i=1;i<60;i++){{const d=new Date(t); d.setDate(d.getDate()+i); const x=localYmd(d); if(!has.has(x)&&!customOn(cu,x).length&&!(getAttended()[x]||[]).length){{ds=x;break}}}}
      showSearch(); setMyCal('cmp'); pickSearch('work','{W}'); _myCalYM=ds.slice(0,7); myCalPick(ds);
      const a=(document.querySelector('.mycal .mg-none')||{{}}).textContent; setMyCal(''); closeSearch(); return [ds,a]}})()""")
    check("[12/6 B11] 그날 상자 빈 날 '이날은 회차가 없어요'", isinstance(em, list) and em[1] == '이날은 회차가 없어요', em)
    nd = await es(pg, "(async()=>{showSearch(); await ensureCatalog(); const q=document.getElementById('srch-q'); q.value='2031-02-03'; renderSearch(); const t=document.getElementById('srch-results').innerText; closeSearch(); return t})()")
    check("[12/6 B11] 날짜 찾기 빈 날 '이날은 공연이 없어요'", isinstance(nd, str) and '이날은 공연이 없어요' in nd and '그날' not in nd, nd)
    jd = await es(pg, f"""async(D)=>{{await openDay(D[0]); await new Promise(r=>setTimeout(r,400));
      const day=[...document.querySelectorAll('#sheet-content .session-row')].filter(r=>r.textContent.includes('출장테스트')||r.textContent.includes('레드북테스트')).map(r=>r.querySelector('.session-time').textContent.trim());
      closeOverlays(); showSearch(); setMyCal('cmp'); pickSearch('work','{W}'); _myCalYM=D[0].slice(0,7); myCalPick(D[0]);
      const box=[...document.querySelectorAll('.mycal .mg-row.mine')].filter(r=>r.textContent.includes('출장테스트')||r.textContent.includes('레드북테스트')).map(r=>r.querySelector('.mg-t').textContent.trim());
      return [day, box]}}""", D)
    check("[12/6 B11] 시각 없는 내 일정은 날짜 창·그날 상자 모두 '종일'", jd == [['종일', '종일'], ['종일', '종일']], jd)
    # ✕ — 글자 크기 같고 누르는 영역 40×40 (가운데에서 ±19px 가 그 버튼)
    XH = """(sel=>{const b=document.querySelector(sel); if(!b||!b.getClientRects().length) return sel+' 없음'; const r=b.getBoundingClientRect(), cx=r.left+r.width/2, cy=r.top+r.height/2;
      const hit=[[-19,0],[19,0],[0,-19],[0,19]].every(([dx,dy])=>{const e=document.elementFromPoint(cx+dx,cy+dy); return e===b||b.contains(e)});
      return [getComputedStyle(b).fontSize, hit]})"""
    xs = {}
    xs['그날 상자'] = await es(pg, f"{XH}('.mycal .mg-hd .mg-x')")
    xs['찾기 칸'] = await es(pg, f"{XH}('#home-search .hs-bar .hs-close')")
    await es(pg, "setMyCal(''); closeSearch()")
    await es(pg, "D=>openDay(D[0])", D); await pg.wait_for_timeout(500)
    xs['날짜 창'] = await es(pg, f"{XH}('#sheet-close')")
    await es(pg, "closeOverlays()")
    await es(pg, f"S=>openEvSess('{W}',S[0].ds,S[0].time,'',-1)", S); await pg.wait_for_timeout(300)
    xs['회차 자세히'] = await es(pg, f"{XH}('#ov-ev .custom-close')")
    await es(pg, "closeEvSheet()")
    await es(pg, f"S=>openExtraRec(S[0].ds,S[0].time,'{W}','','new')", S); await pg.wait_for_timeout(400)
    xs['기록 창'] = await es(pg, f"{XH}('#ov-extra-rec .custom-close')")
    await es(pg, "closeExtraRec()")
    check('[12/6 B11] 닫기 ✕: 날짜 창·회차 자세히·기록 창·찾기 칸·그날 상자 모두 16px, 누르는 영역 40×40 이상',
          all(isinstance(v, list) and v == ['16px', True] for v in xs.values()), xs)
    fh = await es(pg, """async()=>{await openCustomForm(todayStr); await new Promise(r=>setTimeout(r,400)); const sh=document.getElementById('sheet-custom'); sh.scrollTop=500; await new Promise(r=>setTimeout(r,100));
      const hd=sh.querySelector('.custom-hd'), a=hd.getBoundingClientRect(), b=sh.getBoundingClientRect(); const x=hd.querySelector('.custom-close');
      const r=[sh.scrollTop>0, getComputedStyle(hd).position, Math.abs(a.top-b.top)<=1, document.elementFromPoint(x.getBoundingClientRect().left+5, x.getBoundingClientRect().top+5)===x]; closeCustomForm(); return r}""")
    check('[12/6 B11] 내 일정 폼: 내려도 머리(제목 + ✕) 고정', fh == [True, 'sticky', True, True], fh)
    await pg.wait_for_timeout(200); await pg.screenshot(path=os.path.join(OUT, 'fix1206.png'))
    await es(pg, "localStorage.removeItem(CUSTOM_KEY)")
    check('[12/6] 검사 중 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()


# 12/6 정보만 탭 페이지 회차 목록 = 찾기 작품 카드 목록 줄(mlRow) — 상자 없음, 내 표는 시각 아래, 그 회차 이벤트 줄, 위 이벤트는 같은 이름 한 번
async def fix1206b(b):
    pg, errs = await page(b)
    await pg.set_viewport_size({'width': 360, 'height': 780})
    W = 'show_sweeney2026'
    await es(pg, f"id=>heartWork(id)", W); await settle(pg, 2500)
    S = await es(pg, f"""(()=>{{const ss=(schedules['{W}']||[]).filter(s=>s.date>todayStr&&s.time).sort((a,b)=>(a.date+a.time).localeCompare(b.date+b.time));
      const d=[...new Set(ss.map(s=>s.date))].slice(0,4).map(x=>ss.find(s=>s.date===x)); if(d.length<4) return null;
      const r=(id,s,o)=>({{id,date:s.date,time:s.time,show:'스위니토드',seatZone:'B',seatNumber:3,status:'',...o}});
      localStorage.setItem(recKeyOf('{W}'), JSON.stringify([r('a',d[0],{{}}), r('b',d[1],{{tentative:true}}), r('c',d[2],{{status:'양도',transferTo:'친구'}}), r('d',d[3],{{}}), r('e',d[3],{{seatNumber:4}})]));
      return d.map(s=>({{ds:s.date,time:s.time}}))}})()""")
    if not isinstance(S, list):
        check('[12/6b] 준비: 스위니토드 앞으로 회차 넷', False, S); await pg.context.close(); return
    await es(pg, f"switchView('{W}')"); await settle(pg, 1500)
    g = await es(pg, f"""(S)=>{{const fr=document.getElementById('frame-{W}'); const rows=[...fr.querySelectorAll('.xp-list.srch-sess > .srch-row.ml-b')];
      const at=x=>rows.find(r=>r.dataset.ds===x.ds&&r.querySelector('.ml-t').textContent===x.time);
      const mk=r=>{{const m=r&&r.querySelector('.ml-mk'); if(!m) return null; const t=r.querySelector('.ml-t').getBoundingClientRect(), b=m.getBoundingClientRect();
        return [m.textContent.replace(/\\s+/g,' ').trim(), b.top>=t.bottom-1 && Math.abs(b.left-t.left)<4, m.parentElement===r && getComputedStyle(m).gridColumnStart==='2']}};
      const box=rows.filter(r=>{{const c=getComputedStyle(r); return parseFloat(c.borderLeftWidth)>0||parseFloat(c.borderRightWidth)>0||parseFloat(c.borderBottomWidth)>0||parseFloat(c.borderRadius)>0}}).length;
      const old=fr.querySelectorAll('.xp-sess,.xp-mark,.wk-ev').length+(fr.innerText.includes('🎫')?1:0);
      const evRow=rows.filter(r=>r.querySelector('.ml-c em')).map(r=>r.querySelector('.ml-c em').textContent);
      const want=rows.slice(0,40).map(r=>{{const ds=r.dataset.ds, t=r.querySelector('.ml-t').textContent; return [...new Set(eventsOf({{id:'{W}'}}).filter(e=>e.name&&evAt(e,ds,t)).map(e=>e.name))].join(' · ')}});
      const got=rows.slice(0,40).map(r=>{{const e=r.querySelector('.ml-c em'); return e?e.textContent:''}});
      const d1=rows.filter(r=>r.querySelector('.ml-d').textContent.trim()).length, days=new Set(rows.map(r=>r.dataset.ds)).size;
      const ev=[...fr.querySelectorAll('.srch-ev-row .ml-evl > span')].map(x=>x.textContent.trim()), names=ev.map(t=>t.replace(/\\s[\\d/~, ]+$/,''));
      return {{n:rows.length, box, old, marks:S.map(x=>mk(at(x))), evOk:JSON.stringify(got)===JSON.stringify(want), evN:evRow.length, d1, days,
        ev, dupe:names.length-new Set(names).size, cast:rows.every(r=>r.querySelector('.ml-c .cn')), info:fr.querySelector('.xp-info').textContent,
        links:[...fr.querySelectorAll('.srch-link')].map(a=>a.textContent.trim())}}}}""", S)
    ok = isinstance(g, dict)
    check('[12/6b] 정보만 탭 회차 줄: 작품 카드와 같은 줄(.srch-sess .ml-b), 상자(테두리·둥근 모서리) 없음, 옛 칸(.xp-sess·🎫·빨간 칩) 없음',
          ok and g['n'] > 5 and g['box'] == 0 and g['old'] == 0 and g['cast'], g)
    check("[12/6b] 내 표는 시각 바로 아래: ● 예매 / ○ 미정 / ○ 양도 / 두 장이면 '예매 2'",
          ok and [m and m[0] for m in g['marks']] == ['예매', '미정', '양도', '예매 2'] and all(m and m[1] and m[2] for m in g['marks']), ok and g['marks'])
    check('[12/6b] 줄마다 그 회차 이벤트(회색 em), 날짜는 그날 첫 줄에만', ok and g['evOk'] and g['evN'] > 0 and g['d1'] == g['days'], ok and [g['evOk'], g['evN'], g['d1'], g['days']])
    check("[12/6b] 위 이벤트는 '이벤트' 회색 줄, 같은 이름은 한 번(날짜 모음: '스페셜 기프트 증정 12/04~12/06, 01/28, 01/31')",
          ok and g['dupe'] == 0 and any(t.startswith('스페셜 기프트 증정 ') and t.count('01/31') == 1 for t in g['ev']), ok and g['ev'])
    check("[12/6b] 머리 기간 MM/DD~MM/DD · 링크(공식 계정·예매처) 그대로", ok and re.search(r'\d\d/\d\d~\d\d/\d\d', g['info']) and g['links'] and g['links'][0].startswith('𝕏 공식 계정'), ok and [g['info'], g['links']])
    # 줄을 누르면 회차 자세히(12/6 D1 — 예전엔 날짜 상세)
    t = await es(pg, f"""async(S)=>{{const r=[...document.querySelectorAll('#frame-{W} .ml-b')].find(r=>r.dataset.ds===S[0].ds); r.click(); await new Promise(z=>setTimeout(z,600));
      const o=document.getElementById('ov-ev').classList.contains('open'), d=document.getElementById('ov-detail').classList.contains('open'), t=document.getElementById('ev-sheet-title').textContent; closeEvSheet(); return [o, d, t.includes(mdDow(S[0].ds).slice(0,5))]}}""", S)
    check('[12/6b → D1] 회차 줄 누르면 그 회차 자세히(날짜 상세 아님)', t == [True, False, True], t)
    # 지난 회차 단추 — 작품 카드와 같은 '지난 회차 N개 ▾' / '접기 ▴' (12/6 3차 13)
    p = await es(pg, f"""(()=>{{const fr=document.getElementById('frame-{W}'); const b=[...fr.querySelectorAll('.srch-back')].find(x=>x.textContent.includes('지난 회차')); if(!b) return 'none';
      const n0=fr.querySelectorAll('.ml-b').length; b.click(); const fr2=document.getElementById('frame-{W}'); const n1=fr2.querySelectorAll('.ml-b').length, fold=[...fr2.querySelectorAll('.srch-back')].some(x=>x.textContent.trim()==='접기 ▴');
      [...fr2.querySelectorAll('.srch-back')].find(x=>x.textContent.includes('접기')).click(); return [n1>n0, fold, document.getElementById('frame-{W}').querySelectorAll('.ml-b').length===n0]}})()""")
    check('[12/6b] 지난 회차 보기·접기 그대로', p == 'none' or p == [True, True, True], p)
    # 기타 페이지 — 같은 줄, 공연마다 예매처
    await es(pg, "addExtraApp(false)"); await settle(pg, 2000)
    x = await es(pg, """(()=>{extraShows=[{id:'aaa',name:'겨울 콘서트',venue:'예술의전당',url:'https://example.com',firstDate:'2026-12-20',lastDate:'2026-12-21'},{id:'bbb',name:'갈라 쇼',url:'https://example.com',firstDate:'2026-12-27',lastDate:'2026-12-27'}];
      schedules[EXTRA_ID]=[{date:'2026-12-20',time:'18:00',cast1:'가',_show:'겨울 콘서트',_showId:'aaa'},{date:'2026-12-21',time:'15:00',cast1:'나',_show:'겨울 콘서트',_showId:'aaa'},{date:'2026-12-27',time:'17:00',cast1:'다',_show:'갈라 쇼',_showId:'bbb'}];
      saveExtraRecords([{id:'x1',date:'2026-12-21',time:'15:00',show:'겨울 콘서트',showId:'aaa',status:''}]); renderExtraPage(EXTRA_ID);
      const fr=document.getElementById('frame-'+EXTRA_ID); if(!fr) return 'noframe';
      return [...fr.querySelectorAll('.xp-show')].map(s=>[s.querySelectorAll('.srch-sess .ml-b').length, [...s.querySelectorAll('.ml-mk')].map(m=>m.textContent.trim()), s.querySelector('.srch-link')?.textContent.trim()])})()""")
    check("[12/6b] 기타 페이지도 같은 줄(공연마다 회차·내 표·'예매처')", x == [[2, ['예매'], '예매처 ›'], [1, [], '예매처 ›']], x)
    check('[12/6b] 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()


# 12/6 3차 리뷰(review-1206 고칠 것 3~10·12·14·15) + D1(회차 줄 = 회차 자세히, 닫으면 연 화면으로)
# 대비 재기: 캔버스로 어떤 CSS 색(oklch·color-mix)이든 rgb 로, 바탕은 위로 올라가며 반투명을 겹쳐 셈
CR = """(el=>{const cv=document.createElement('canvas'); cv.width=cv.height=1; const cx=cv.getContext('2d',{willReadFrequently:true});
  const rgba=c=>{cx.clearRect(0,0,1,1); cx.fillStyle='#000'; cx.fillStyle=c; cx.fillRect(0,0,1,1); const d=cx.getImageData(0,0,1,1).data; return [d[0],d[1],d[2],d[3]/255]};
  const over=(t,b)=>[0,1,2].map(i=>t[i]*t[3]+b[i]*(1-t[3])).concat(1);
  let bgs=[]; for(let e=el;e;e=e.parentElement){const c=getComputedStyle(e).backgroundColor; const v=rgba(c); if(v[3]>0) bgs.push(v); if(v[3]>=1) break;}
  let bg=[255,255,255,1]; if(!bgs.length||bgs[bgs.length-1][3]<1) bg=rgba(getComputedStyle(document.body).backgroundColor);
  for(let i=bgs.length-1;i>=0;i--) bg=over(bgs[i],bg);
  const fg=over(rgba(getComputedStyle(el).color),bg);
  const L=c=>{const f=x=>{x/=255;return x<=0.03928?x/12.92:Math.pow((x+0.055)/1.055,2.4)}; return 0.2126*f(c[0])+0.7152*f(c[1])+0.0722*f(c[2])};
  const a=L(fg),b=L(bg); return Math.round((Math.max(a,b)+0.05)/(Math.min(a,b)+0.05)*100)/100})"""


async def fix1206c(b):
    pg, errs = await page(b)
    await pg.set_viewport_size({'width': 360, 'height': 780})
    W = 'show_hatshepsut2026'
    # 하트셉수트를 노란 작품색으로 달력에 넣고, 앞으로 회차 넷: ① 예매 두 장 ② 예매 한 장 ③ 예매 + 양도 ④ 표 없음
    YHAT = HAT.replace("color:'#d08a2e'", "color:'#f2c500'")
    await es(pg, f"localStorage.setItem(HUB_NS+'apps', JSON.stringify([{YHAT}]))")
    await pg.reload(); await settle(pg, 3000); await es(pg, "ensureCatalog()"); await settle(pg, 2500)
    S = await es(pg, f"""(()=>{{const ss=(schedules['{W}']||[]).filter(s=>s.date>todayStr&&s.time).sort((a,b)=>(a.date+a.time).localeCompare(b.date+b.time));
      const pick=[...new Set(ss.map(s=>s.date))].slice(0,5).map(d=>ss.find(s=>s.date===d)); return pick.map(s=>s&&({{ds:s.date,time:s.time}}))}})()""")
    if not isinstance(S, list) or len(S) < 5 or not all(S):
        check('[12/6c] 준비: 하트셉수트 앞으로 회차 다섯', False, S); await pg.context.close(); return
    SEED = f"""(S)=>localStorage.setItem(HUB_NS+'rec_hatshepsut2026', JSON.stringify([
        {{id:'a1',date:S[0].ds,time:S[0].time,show:'하트셉수트',seatZone:'B',seatNumber:1,status:''}},
        {{id:'a2',date:S[0].ds,time:S[0].time,show:'하트셉수트',seatZone:'B',seatNumber:2,status:''}},
        {{id:'b1',date:S[1].ds,time:S[1].time,show:'하트셉수트',seatZone:'C',seatNumber:5,status:''}},
        {{id:'c1',date:S[2].ds,time:S[2].time,show:'하트셉수트',seatZone:'D',seatNumber:3,status:''}},
        {{id:'c2',date:S[2].ds,time:S[2].time,show:'하트셉수트',seatZone:'D',seatNumber:4,status:'양도',transferTo:'친구'}}]))"""
    await es(pg, SEED, S)
    GRP = f"""(S)=>{{const w=catalog('all').works.find(x=>x.id==='{W}');
      const list=S.slice(0,4).map((x,i)=>({{name:'가짜 이벤트',startDate:x.ds,endDate:x.ds,times:[x.time],description:'M'+(i+1)+'. 넘버 '+i+' (커튼콜 촬영이 가능한 회차예요)'}}));
      _evGroups=[{{w,name:'가짜 이벤트',list}}]; openEvGroup(0);}}"""
    W8 = "new Promise(r=>setTimeout(r,350))"
    st = "(()=>({ev:document.getElementById('ov-ev').classList.contains('open'), rec:document.getElementById('ov-extra-rec').classList.contains('open'), day:document.getElementById('ov-detail').classList.contains('open'), note:document.getElementById('ov-note').classList.contains('open'), title:document.getElementById('ev-sheet-title').textContent}))()"

    # ── 9 이벤트 창 회차 줄: 예매 + 양도 = ● 예매 · ○ 양도 / 7 회차별 내용 회색 ──
    g = await es(pg, f"""async(S)=>{{({GRP})(S); await {W8};
      const rows=[...document.querySelectorAll('#ev-sheet-body .ev-sess')].map(r=>[...r.querySelectorAll('.ev-sess-when .ml-mark')].map(x=>x.className.replace('ml-mark','').trim()+':'+x.textContent.trim()).join(','));
      const note=document.querySelector('#ev-sheet-body .ev-sess-note'), probe=document.createElement('i'); probe.style.color='var(--text3)'; document.body.appendChild(probe);
      const r={{rows, note:note&&note.textContent, nc:note&&getComputedStyle(note).color, t3:getComputedStyle(probe).color}}; probe.remove(); closeEvSheet(); return r}}""", S)
    check("[12/6c 9] 이벤트 창 회차 줄: 예매·양도 섞이면 '● 예매' + 회색 '○ 양도', 두 장 '예매 2', 양도만 아닌 줄은 그대로",
          isinstance(g, dict) and g['rows'][:4] == ['book:예매 2', 'book:예매', 'book:예매,sold:양도', ''], g)
    check('[12/6c 7] 이벤트 창 회차별 내용(.ev-sess-note)은 회색(--text3), 보라 아님', isinstance(g, dict) and g['note'] and g['nc'] == g['t3'], g)

    # ── 8 이벤트 창 → 기록 창 → 닫기/저장 → 이벤트 창 ──
    a = await es(pg, f"""async(S)=>{{const o={{}}; ({GRP})(S); await {W8};
      document.querySelectorAll('#ev-sheet-body .ev-sess .ev-btn')[3].click(); await {W8}; o.open={st};
      closeExtraRec(); await {W8}; o.close={st};
      document.querySelectorAll('#ev-sheet-body .ev-sess .ev-btn')[3].click(); await {W8};
      document.getElementById('xr-zone').value='F'; document.getElementById('xr-num').value='9'; await saveExtraRec(); await {W8}; o.save={st};
      o.mk=[...document.querySelectorAll('#ev-sheet-body .ev-sess')][3].querySelector('.ml-mark')?.textContent.trim()||'';
      closeEvSheet(); await {W8}; o.end={st}; return o}}""", S)
    ok = isinstance(a, dict) and a['open']['rec'] and not a['open']['ev'] and a['close']['ev'] and '가짜 이벤트' in a['close']['title'] and not a['close']['rec'] \
        and a['save']['ev'] and '가짜 이벤트' in a['save']['title'] and a['mk'] == '예매' and not a['save']['day'] and not a['end']['ev'] and not a['end']['day']
    check("[12/6c 8] 이벤트 창 '+ 예매 기록' → 기록 창: 닫으면 이벤트 창으로, 저장하면 바뀐 표시(● 예매)로 이벤트 창, 이벤트 창을 닫으면 끝", ok, a)
    await es(pg, SEED, S)
    c = await es(pg, f"""async(S)=>{{const o={{}}; ({GRP})(S); await {W8};
      document.querySelector('#ev-sheet-body .ev-sess .ev-mk-tap').click(); await {W8}; o.sess={st}; o.n0=document.querySelectorAll('#ev-sheet-body .tk-row').length;
      [...document.querySelectorAll('#ev-sheet-body .ev-foot .ev-btn')].find(x=>x.textContent.trim()==='+ 예매 기록').click(); await {W8}; o.rec={st};
      document.getElementById('xr-zone').value='G'; document.getElementById('xr-num').value='1'; await saveExtraRec(); await {W8}; o.saved={st}; o.n1=document.querySelectorAll('#ev-sheet-body .tk-row').length;
      document.querySelector('#ev-sheet-body .tk-row.tap').click(); await {W8}; o.edit={st}; closeExtraRec(); await {W8}; o.editBack={st};
      closeEvSheet(); await {W8}; o.back1={st}; closeEvSheet(); await {W8}; o.back2={st}; return o}}""", S)
    sub = await es(pg, "S=>mdDow(S[0].ds).slice(0,5)", S)
    ok = isinstance(c, dict) and c['sess']['ev'] and sub in c['sess']['title'] and c['rec']['rec'] and c['saved']['ev'] and sub in c['saved']['title'] \
        and c['n1'] == c['n0'] + 1 and c['edit']['rec'] and c['editBack']['ev'] and sub in c['editBack']['title'] \
        and c['back1']['ev'] and '가짜 이벤트' in c['back1']['title'] and not c['back2']['ev'] and not c['back2']['day']
    check('[12/6c 8] 이벤트 창 → (두 장 표시) 회차 자세히 → 기록 창 → 저장: 회차 자세히(표 한 줄 더) → 표 줄 수정 닫기: 회차 자세히 → 닫기: 이벤트 창 → 닫기: 끝', ok, [sub, c])
    m = await es(pg, f"""async(S)=>{{const o={{}}; const k=noteKeyFor('{W}',S[0].ds,{{time:S[0].time}}), n=getNotes(); n[k]={{memo:'메모 하나',photoIds:[]}}; saveNotes(n);
      ({GRP})(S); await {W8}; document.querySelector('#ev-sheet-body .ev-sess .ev-mk-tap').click(); await {W8};
      const hd=[...document.querySelectorAll('#ev-sheet-body .ev-rec-hd')].map(x=>x.textContent.trim()), mh=document.querySelector('#ev-sheet-body .ev-memo-hd');
      o.hd=hd; o.memoNext=!!mh&&mh.nextElementSibling&&mh.nextElementSibling.classList.contains('ev-memo');
      document.querySelector('#ev-sheet-body .ev-memo').click(); await {W8}; o.note={st}; closeNoteForm(); await {W8}; o.noteBack={st};
      window.dispatchEvent(new PopStateEvent('popstate')); await {W8}; o.pop={st}; closeEvSheet(); await {W8}; o.end={st};
      const n2=getNotes(); delete n2[k]; saveNotes(n2); return o}}""", S)
    check("[12/6c 6] 회차 자세히: '내 기록' 아래 '회차 메모' 이름표 바로 다음 회차 메모", isinstance(m, dict) and m['hd'] == ['내 기록', '회차 메모'] and m['memoNext'], m)
    ok = isinstance(m, dict) and m['note']['note'] and m['noteBack']['ev'] and sub in m['noteBack']['title'] and m['pop']['ev'] and '가짜 이벤트' in m['pop']['title'] and not m['end']['ev']
    check('[12/6c 8] 이벤트 창 → 회차 자세히 → 메모 창 닫기: 회차 자세히 → 뒤로(popstate): 이벤트 창 → 닫기: 끝', ok, m)

    # ── D1 날짜 창 이름 줄 → 회차 자세히 → 기록 저장 → 회차 자세히 → 닫기 → 날짜 창 ──
    d = await es(pg, f"""async(S)=>{{const o={{}}; await openDay(S[1].ds); await {W8};
      const row=[...document.querySelectorAll('#sheet-content .session-row')].find(r=>r.querySelector('.ds-tap')); if(!row) return 'no tap';
      const nm=row.querySelector('.ds-tap'); o.more=(nm.querySelector('.ds-more')||{{}}).textContent; o.h=Math.round(nm.getBoundingClientRect().height);
      nm.click(); await {W8}; o.sess={st};
      [...document.querySelectorAll('#ev-sheet-body .ev-foot .ev-btn')].find(x=>x.textContent.trim()==='+ 예매 기록').click(); await {W8};
      document.getElementById('xr-zone').value='H'; document.getElementById('xr-num').value='2'; await saveExtraRec(); await {W8}; o.saved={st};
      closeEvSheet(); await {W8}; o.back={st}; o.date=document.getElementById('sheet-date').textContent; o.want=mdDow(S[1].ds);
      // 표 줄·다른 버튼은 그대로 — 표 줄은 기록 창
      document.querySelector('#sheet-content .tk-row.tap').click(); await {W8}; o.tk={st}; closeExtraRec(); await {W8}; o.tkBack={st};
      closeOverlays(); return o}}""", S)
    ok = isinstance(d, dict) and d['more'] == '›' and d['sess']['ev'] and not d['sess']['day'] and sub not in '' and d['saved']['ev'] and not d['saved']['day'] \
        and d['back']['day'] and not d['back']['ev'] and d['date'] == d['want'] and d['tk']['rec'] and d['tkBack']['day']
    check("[12/6c D1] 날짜 창 회차 이름 줄(끝 '›') → 회차 자세히 → '+ 예매 기록' 저장: 회차 자세히 → 닫기: 날짜 창, 표 줄은 예전처럼 기록 창", ok, d)
    await es(pg, SEED, S)
    # 탭 페이지 회차 줄 → 회차 자세히 → 닫으면 탭 그대로
    await es(pg, f"switchView('{W}')"); await settle(pg, 1200)
    t = await es(pg, f"""async(S)=>{{const r=[...document.querySelectorAll('#frame-{W} .ml-b')].find(r=>r.dataset.ds===S[1].ds); r.click(); await {W8}; const a={st};
      closeEvSheet(); await {W8}; return [a.ev, a.day, {st}.ev, {st}.day, currentView]}}""", S)
    check('[12/6c D1] 정보만 탭 회차 줄 → 회차 자세히, 닫으면 그 탭(날짜 창 안 열림)', t == [True, False, False, False, W], t)

    # ── 10 끝난 정보만 작품 탭: '공연이 끝났어요' 한 줄이 지난 회차 단추 위 ──
    e = await es(pg, f"""(()=>{{const keep=todayStr; todayStr='2099-01-01'; renderExtraPage('{W}'); const fr=document.getElementById('frame-{W}');
      const x=fr.querySelector('.xp-ended'), bk=fr.querySelector('.srch-back'); const r=[x&&x.textContent, !!x&&!!bk&&!!(x.compareDocumentPosition(bk)&Node.DOCUMENT_POSITION_FOLLOWING), bk&&bk.textContent.trim()];
      todayStr=keep; renderExtraPage('{W}'); r.push(!document.getElementById('frame-{W}').querySelector('.xp-ended')); return r}})()""")
    check("[12/6c 10] 끝난 정보만 작품 탭: 회색 '공연이 끝났어요' 한 줄이 '지난 회차 N개 ▾' 위, 공연 중엔 없음",
          isinstance(e, list) and e[0] == '공연이 끝났어요' and e[1] and re.fullmatch(r'지난 회차 \d+개 ▾', e[2] or '') and e[3], e)

    # ── 3 대비 ──
    cr = {}
    for theme in ('light', 'dark'):
        await es(pg, f"setTheme('{theme}')"); await pg.wait_for_timeout(200)
        await es(pg, f"switchView('{W}')"); await pg.wait_for_timeout(300)
        cr[theme + ' 켠 탭'] = await es(pg, f"{CR}(document.getElementById('btn-{W}'))")
        cr[theme + ' 켠 탭(진한 빨강)'] = await es(pg, f"""async()=>{{const b=document.getElementById('btn-{W}'); b.style.transition='none'; b.style.setProperty('--c','#7a1f1f'); await new Promise(r=>setTimeout(r,50)); const r={CR}(b); b.style.setProperty('--c','#f2c500'); return r}}""")
    await es(pg, "setTheme('light')")
    await es(pg, f"""(S)=>{{localStorage.setItem(CUSTOM_KEY, JSON.stringify([{{id:951,kind:'show',name:'주황일정',date:S[1].ds,time:'11:00',color:'#ff9f43'}}])); switchView('cal'); setCalView('week');
      weekStart=sundayOf(new Date(S[1].ds+'T00:00:00')); renderCalendar(); }}""", S)
    await pg.wait_for_timeout(300)
    for theme in ('light', 'dark'):
        await es(pg, f"setTheme('{theme}')"); await pg.wait_for_timeout(200)
        cr[theme + ' 주간 작품 이름'] = await es(pg, f"""(()=>{{const x=[...document.querySelectorAll('#cal-week .wk-app')]; return x.length?Math.min(...x.map(e=>{CR}(e))):'없음'}})()""")
        cr[theme + ' 주간 내 일정 이름(상자 안)'] = await es(pg, f"""(()=>{{const x=[...document.querySelectorAll('#cal-week .wk-sess.mine .wk-app')].filter(e=>e.textContent.includes('주황일정')); return x.length?Math.min(...x.map(e=>{CR}(e))):'없음'}})()""")
    await es(pg, "setTheme('light'); setCalView('month'); openSettings()"); await pg.wait_for_timeout(300)
    cr['light 설정 미리보기 시각'] = await es(pg, f"""(()=>{{const x=[...document.querySelectorAll('#set-chip .chip-pv[data-v="text"] .sess-card-time')]; return x.length?Math.min(...x.map(e=>{CR}(e))):'없음'}})()""")
    await es(pg, "closeSettings(); localStorage.removeItem(CUSTOM_KEY)")
    check('[12/6c 3] 대비 4.5 이상: 켠 탭 이름(라이트·다크, 노랑·진한 빨강), 주간 작품 이름·내 일정 이름(상자 안), 설정 미리보기 시각(라이트)',
          all(isinstance(v, (int, float)) and v >= 4.5 for v in cr.values()), cr)

    # ── 4 이벤트 찾기: 공연 정보 받는 중엔 '불러오는 중…', 다 받으면 다시 그림 ──
    await es(pg, "showSearch()"); await settle(pg, 1500)
    await pg.fill('#srch-q', '커튼콜')
    l4 = await es(pg, """async()=>{_catalogLoading=new Promise(r=>window.__rl=r); renderSearch();
      const a=[!!document.querySelector('#srch-results .srch-ev-wait'), document.querySelectorAll('#srch-results .flt-ev').length, !document.querySelector('#srch-results .set-btn')];
      _catalogLoading=null; window.__rl(); await new Promise(r=>setTimeout(r,200));
      return a.concat([!document.querySelector('#srch-results .srch-ev-wait'), document.querySelectorAll('#srch-results .flt-ev').length])}""")
    check("[12/6c 4] 이벤트 찾기: 받는 중엔 '이벤트' 아래 '불러오는 중…'(일부 목록 없음), 다 받으면 저절로 목록",
          isinstance(l4, list) and l4[0] and l4[1] == 0 and l4[3] and l4[4] > 0, l4)
    # ── 15 결과 없음: 이벤트 같은 말이면 요청 단추 없음 ──
    nr = {}
    for q in ('없는이름커튼콜', '쀍뛟뷁작품'):
        await pg.fill('#srch-q', q); await es(pg, "renderSearch()"); await pg.wait_for_timeout(150)
        nr[q] = await es(pg, "[document.getElementById('srch-results').innerText.includes('찾는 결과가 없어요'), !!document.querySelector('#srch-results .set-btn')]")
    check("[12/6c 15] 결과 없음: 이벤트 같은 말('…커튼콜')은 빈 줄만, 작품 이름 같으면 '작품 추가 요청하기'",
          nr == {'없는이름커튼콜': [True, False], '쀍뛟뷁작품': [True, True]}, nr)

    # ── 5 작품 카드 '이벤트' 행 = 탭 규칙(xpEvLine) ──
    v5 = await es(pg, f"""(S)=>{{window._e5=window._e5||eventsOf; const fake=[{{name:'가짜 기프트',startDate:S[0].ds,endDate:S[1].ds}},{{name:'가짜 기프트',startDate:S[3].ds,endDate:S[3].ds}},{{name:'가짜 단독',startDate:S[4].ds,endDate:S[4].ds,times:[S[4].time]}}];
      eventsOf=w=>w.id!=='{W}'?_e5(w):fake; setMyCal(''); pickSearch('work','{W}');
      const row=document.querySelector('#srch-results .srch-ev-row .ml-evl'); const got=row?[...row.children].map(x=>x.textContent.trim()):null;
      const tmp=document.createElement('div'); tmp.innerHTML=xpEvLine(fake); const want=[...tmp.firstChild.children].map(x=>x.textContent.trim());
      eventsOf=_e5; renderSearch(); return {{got, want}}}}""", S)
    check("[12/6c 5] 작품 카드 '이벤트' 행 = 탭과 같은 xpEvLine(같은 이름 한 번·날짜 모두, 한 회차 날도)",
          isinstance(v5, dict) and v5['got'] and v5['got'] == v5['want'] and sum(1 for x in v5['got'] if x.startswith('가짜 기프트')) == 1 and any(x.startswith('가짜 단독') for x in v5['got']), v5)
    await es(pg, "closeSearch()")

    # ── 9 날짜 찾기: 양도한 내 일정 공연도 '○ 양도' ──
    await es(pg, "S=>localStorage.setItem(CUSTOM_KEY, JSON.stringify([{id:961,kind:'show',name:'넘긴공연',date:S[3].ds,time:'15:00',transferred:true,transferTo:'친구'}]))", S)
    await es(pg, "showSearch()"); await settle(pg, 800)
    await pg.fill('#srch-q', await es(pg, "S=>S[3].ds.slice(5).replace('-','/')", S)); await es(pg, "renderSearch()"); await pg.wait_for_timeout(200)
    d9 = await es(pg, """[...document.querySelectorAll('#srch-results .srch-cu')].map(r=>[r.querySelector('.srch-name').textContent.trim(), [...r.querySelectorAll('.ml-mark')].map(x=>x.className.replace('ml-mark','').trim()+':'+x.textContent.trim()).join(',')])""")
    check("[12/6c 9] 날짜 찾기: 양도한 내 일정 공연도 회색 '○ 양도'(허브 표 줄과 같게)", isinstance(d9, list) and any('넘긴공연' in n and mk == 'sold:양도' for n, mk in d9), d9)
    await es(pg, "localStorage.removeItem(CUSTOM_KEY); closeSearch()")

    # ── 12 같은 버튼은 한 모양 ──
    await es(pg, "S=>localStorage.setItem(CUSTOM_KEY, JSON.stringify([{id:971,kind:'show',name:'수정검사',date:S[1].ds,time:'10:00'}]))", S)
    bt = await es(pg, f"""async(S)=>{{await addPresetById('app_narcissus2026',true); renderFrames(); await ensureCatalog();
      const N=rowsOf(catalog('all').works.find(w=>w.id==='app_narcissus2026')).filter(s=>s.date>=todayStr)[0]; if(!N) return 'no nar';
      const nk=recKeyOf('app_narcissus2026'), nkeep=localStorage.getItem(nk); localStorage.setItem(nk, JSON.stringify([{{id:'nz',date:N.date,time:N.time,isBooked:true,status:'관람'}}]));
      const pick=el=>{{if(!el) return null; const c=getComputedStyle(el); return [c.fontSize,c.fontWeight,c.color,c.borderTopWidth+' '+c.borderTopStyle]}};
      const pill=el=>{{if(!el) return null; const c=getComputedStyle(el); return [c.fontSize,c.fontWeight,c.color,c.borderTopColor,c.borderTopWidth,Math.round(el.getBoundingClientRect().height),c.borderRadius]}};
      const o={{}};
      await openDay(N.date); await {W8}; o.goDay=pick([...document.querySelectorAll('#sheet-content .ds-go')].find(x=>x.textContent.trim()==='전용 페이지 ›')); closeOverlays();
      openEvSess('app_narcissus2026',N.date,N.time||'','',-1); o.goEv=pick([...document.querySelectorAll('#ev-sheet-body .ev-foot button')].find(x=>x.textContent.trim()==='전용 페이지 ›')); closeEvSheet();
      showSearch(); pickSearch('work','app_narcissus2026'); o.goCard=pick(document.querySelector('#srch-results .srch-tag.go')); closeSearch();
      await openDay(S[1].ds); await {W8};
      o.addDay=pill([...document.querySelectorAll('#sheet-content .ds-add')].find(x=>x.textContent.includes('예매 기록')));
      o.editTk=pick(document.querySelector('#sheet-content .tk-edit')); o.editCu=pick([...document.querySelectorAll('#sheet-content .ds-go')].find(x=>x.textContent.trim()==='수정 ›'));
      o.dotTk=[...document.querySelectorAll('#sheet-content .tk-st i')].map(i=>i.getBoundingClientRect().width)[0]; closeOverlays();
      openEvSess('{W}',S[3].ds,S[3].time,'',-1); o.addEv=pill([...document.querySelectorAll('#ev-sheet-body .ev-foot .ev-btn')].find(x=>x.textContent.trim()==='+ 예매 기록')); closeEvSheet();
      ({GRP})(S); o.addGrp=pill(document.querySelector('#ev-sheet-body .ev-sess .ev-btn')); o.dotMl=document.querySelector('#ev-sheet-body .ml-mark i').getBoundingClientRect().width; closeEvSheet();
      if(nkeep) localStorage.setItem(nk,nkeep); else localStorage.removeItem(nk); return o}}""", S)
    ok = isinstance(bt, dict)
    check("[12/6c 12] '전용 페이지 ›' 한 모양(날짜 창·회차 자세히·작품 카드: 12px 700 회색, 테두리 없음)",
          ok and bt['goDay'] and bt['goDay'] == bt['goEv'] == bt['goCard'] and bt['goDay'][:2] == ['12px', '700'] and bt['goDay'][3].startswith('0px'), bt if ok else bt)
    check("[12/6c 12] '+ 예매 기록' 한 모양(날짜 창 알약 = 회차 자세히 = 이벤트 창 줄: 12px 700 보라·연보라 테두리·높이 32)",
          ok and bt['addDay'] and bt['addDay'] == bt['addEv'] == bt['addGrp'] and bt['addDay'][5] == 32, ok and [bt['addDay'], bt['addEv'], bt['addGrp']])
    check("[12/6c 12] '수정 ›' 표 줄·내 일정 같은 굵기·크기(조용한 11px 400)", ok and bt['editTk'] and bt['editCu'] and bt['editTk'][:3] == bt['editCu'][:3] and bt['editTk'][1] == '400', ok and [bt['editTk'], bt['editCu']])
    check('[12/6c 12] ●/○ 한 크기(날짜 창 표 줄 = 목록 표시 8px)', ok and bt['dotTk'] == bt['dotMl'] == 8, ok and [bt['dotTk'], bt['dotMl']])
    await es(pg, "localStorage.removeItem(CUSTOM_KEY)")

    # ── 14 출연 칸을 떠나면 끝의 ', ' 정리 ──
    cb = await es(pg, """async()=>{await openCustomForm(todayStr); await new Promise(r=>setTimeout(r,300)); const el=document.getElementById('cf-cast');
      el.focus(); el.value='이한솔, 홍승안, '; el.blur(); const a=el.value; el.focus(); el.value='이한솔'; el.blur(); const b=el.value; closeCustomForm(); return [a,b]}""")
    check("[12/6c 14] 출연 칸을 떠나면 끝의 ', ' 를 지움", cb == ['이한솔, 홍승안', '이한솔'], cb)
    await pg.screenshot(path=os.path.join(OUT, 'fix1206c.png'))
    check('[12/6c] 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()


# ── 12/6 넷째: 기록 창 사진 칸(= 그 회차 메모 사진) · '관람 메모' → '회차 메모' ──
def _png(rgb, n=24):
    import zlib, struct
    raw = b''.join(b'\x00' + bytes(rgb) * n for _ in range(n))
    ch = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return b'\x89PNG\r\n\x1a\n' + ch(b'IHDR', struct.pack('>IIBBBBB', n, n, 8, 2, 0, 0, 0)) + ch(b'IDAT', zlib.compress(raw)) + ch(b'IEND', b'')


async def fix1206d(b):
    pg, errs = await page(b)
    await pg.set_viewport_size({'width': 360, 'height': 780})
    W = 'show_hatshepsut2026'
    await es(pg, f"localStorage.setItem(HUB_NS+'apps', JSON.stringify([{HAT}]))")
    await pg.reload(); await settle(pg, 3000); await es(pg, "ensureCatalog()"); await settle(pg, 2500)
    S = await es(pg, f"""(()=>{{const ss=(schedules['{W}']||[]).filter(s=>s.date>todayStr&&s.time).sort((a,b)=>(a.date+a.time).localeCompare(b.date+b.time));
      const pick=[...new Set(ss.map(s=>s.date))].slice(0,3).map(d=>ss.find(s=>s.date===d)); return pick.map(s=>s&&({{ds:s.date,time:s.time}}))}})()""")
    if not isinstance(S, list) or len(S) < 3 or not all(S):
        check('[12/6d] 준비: 하트셉수트 앞으로 회차 셋', False, S); await pg.context.close(); return
    await es(pg, f"""(S)=>{{localStorage.setItem(HUB_NS+'rec_hatshepsut2026', JSON.stringify([
        {{id:'p1',date:S[0].ds,time:S[0].time,show:'하트셉수트',seatZone:'B',seatNumber:1,status:''}},
        {{id:'p2',date:S[0].ds,time:S[0].time,show:'하트셉수트',seatZone:'B',seatNumber:2,status:''}}])); localStorage.removeItem(HUB_NS+'notes')}}""", S)
    W8 = "new Promise(r=>setTimeout(r,350))"
    K = f"(S,i)=>noteKeyFor('{W}',S[i].ds,{{time:S[i].time}})"
    NOTE = f"async(S,i)=>{{const n=getNotes()[({K})(S,i)]||{{}}; const ids=n.photoIds||[]; const m=await PhotoDB.getMany(ids); return {{memo:n.memo||'', ids, alive:ids.filter(x=>m[x]).length}}}}"
    THUMBS = "(id=>document.querySelectorAll('#'+id+' .note-thumb-item').length)"
    RED, BLUE, GREEN = _png((200, 40, 40)), _png((40, 60, 200)), _png((40, 160, 60))

    async def add_files(sel, *bufs):
        await pg.set_input_files(sel, files=[{'name': f'p{i}.png', 'mimeType': 'image/png', 'buffer': x} for i, x in enumerate(bufs)])
        await pg.wait_for_timeout(600)   # FileReader + 줄이기

    # 1 기록 창 사진 칸: 메모 다음·버튼 앞, '사진 (선택)', 회색 안내 한 줄
    lay = await es(pg, f"""async(S)=>{{openExtraRec(S[0].ds,S[0].time,'{W}','','p1'); await _xr.photosReady;
      const row=document.getElementById('xr-photo-row'), memoRow=document.getElementById('xr-memo').closest('.form-row');
      const after=!!(memoRow.compareDocumentPosition(row)&Node.DOCUMENT_POSITION_FOLLOWING), beforeBtn=!!(row.compareDocumentPosition(document.querySelector('#ov-extra-rec .form-actions'))&Node.DOCUMENT_POSITION_FOLLOWING);
      return [row.querySelector('.form-label').textContent, row.querySelector('.hint').textContent, after, beforeBtn, row.offsetParent!==null, {THUMBS}('xr-photos-area')]}}""", S)
    check("[12/6d] 기록 창: 메모 다음·버튼 앞에 '사진 (선택)' + '이 회차 사진 — 같은 회차 표끼리 같이 써요', 처음엔 사진 없음",
          lay == ['사진 (선택)', '이 회차 사진 — 같은 회차 표끼리 같이 써요', True, True, True, 0], lay)

    # 2 기록 창에서 넣고 저장 → 회차 메모 창에 같은 사진
    await add_files('#xr-photo-file', RED)
    n1 = await es(pg, f"{THUMBS}('xr-photos-area')")
    a = await es(pg, f"""async(S)=>{{await saveExtraRec(); await {W8}; const n=await ({NOTE})(S,0);
      await openNoteForm(({K})(S,0),'하트셉수트'); const t={THUMBS}('note-photos-area'), p=_notePendingPhotos.length; closeNoteForm(); closeOverlays(); return [n.ids.length, n.alive, t, p]}}""", S)
    check('[12/6d] 기록 창에서 사진 넣고 저장 → 회차 메모(notes photoIds)에 저장, 회차 메모 창에 같은 사진', n1 == 1 and a == [1, 1, 1, 1], [n1, a])

    # 3 회차 메모 창에서 넣고(글도) 저장 → 기록 창(같은 회차 다른 표 p2)에 두 장
    b2 = await es(pg, f"""async(S)=>{{await openNoteForm(({K})(S,0),'하트셉수트'); document.getElementById('note-memo-input').value='예매내역서 · 받은 사람 친구'; return {THUMBS}('note-photos-area')}}""", S)
    await add_files('#note-file', BLUE)
    c = await es(pg, f"""async(S)=>{{await saveNoteForm(); await {W8}; closeOverlays();
      openExtraRec(S[0].ds,S[0].time,'{W}','','p2'); await _xr.photosReady; const t={THUMBS}('xr-photos-area'); const hint=document.querySelector('#xr-photo-row .hint').textContent; return [t, _xr.photos.length, hint]}}""", S)
    check('[12/6d] 회차 메모 창에서 사진 넣고 저장 → 같은 회차 다른 표의 기록 창 사진 칸에 두 장(같은 회차 표끼리 같이)', b2 == 1 and isinstance(c, list) and c[:2] == [2, 2], [b2, c])
    # 스크린샷 — 기록 창 사진 칸(라이트·다크, 360)
    await es(pg, "setTheme('light'); document.querySelector('#ov-extra-rec .sheet').scrollTop=9999"); await pg.wait_for_timeout(500)
    await pg.screenshot(path=os.path.join(OUT, 'rec_photos_light_360.png'))
    await es(pg, "setTheme('dark')"); await pg.wait_for_timeout(300)
    await pg.screenshot(path=os.path.join(OUT, 'rec_photos_dark_360.png'))
    await es(pg, "setTheme('light')")

    # 4 취소는 저장 안 함 — 사진 하나 지우고 하나 넣고 취소(닫기)
    await add_files('#xr-photo-file', GREEN)
    d = await es(pg, f"""async(S)=>{{const before=await ({NOTE})(S,0); removeFieldPhoto('xr',0); const shown={THUMBS}('xr-photos-area');
      closeExtraRec(); await {W8}; closeOverlays(); const after=await ({NOTE})(S,0);
      return [shown, JSON.stringify(before)===JSON.stringify(after), after.ids.length, after.memo]}}""", S)
    check('[12/6d] 기록 창에서 사진을 넣고·지우고 취소 → 회차 메모 사진·글 그대로', d == [2, True, 2, '예매내역서 · 받은 사람 친구'], d)
    # 사진 하나 지우고 저장 → 사진만 바뀌고 회차 메모 글은 그대로, 빠진 사진은 저장소에서도 지움
    e = await es(pg, f"""async(S)=>{{const before=await ({NOTE})(S,0); openExtraRec(S[0].ds,S[0].time,'{W}','','p1'); await _xr.photosReady; removeFieldPhoto('xr',0);
      await saveExtraRec(); await {W8}; closeOverlays(); const after=await ({NOTE})(S,0); const gone=await PhotoDB.getMany([before.ids[0]]);
      return [after.ids.length, after.ids[0]===before.ids[1], after.memo, !gone[before.ids[0]]]}}""", S)
    check('[12/6d] 기록 창에서 사진 하나 지우고 저장 → 남은 사진 id 그대로·회차 메모 글 그대로·지운 사진은 저장소에서도', e == [1, True, '예매내역서 · 받은 사람 친구', True], e)

    # 5 표를 지울 때 — 다른 표가 남으면 묻지 않고 회차 사진을 둔다. 마지막 한 장이면 '같이 지울까요?' 를 묻는다(12/6 사용자 '물어봐').
    #   여기서는 그 물음에 '아니요' → 사진·글 남음
    f = await es(pg, f"""async(S)=>{{const before=await ({NOTE})(S,0); const asked=[]; const oc=window.confirm;
      window.confirm=m=>{{asked.push(m); return !/회차 메모/.test(m)}};
      for (const rid of ['p1','p2']) {{ openExtraRec(S[0].ds,S[0].time,'{W}','',rid); await _xr.photosReady; await deleteExtraRec(); await {W8}; }}
      window.confirm=oc; if (asked.filter(m=>/회차 메모/.test(m)).length!==1) return ['asked', asked];
      closeOverlays(); const after=await ({NOTE})(S,0); const left=extraRecords(recKeyOf('{W}')).length;
      return [left, JSON.stringify(before)===JSON.stringify(after), after.alive]}}""", S)
    check('[12/6d] 표를 지울 때 마지막 한 장에서만 회차 메모를 같이 지울지 묻고, 아니요면 사진·글 남음', f == [0, True, 1], f)

    # 6 옛 0.18.5 모양 회차 메모(memo + photoIds, 표 없음) → 기록 창 사진 칸에 보임, 손대지 않고 저장하면 그대로
    g = await es(pg, f"""async(S)=>{{const jpg=(()=>{{const c=document.createElement('canvas');c.width=c.height=8;const x=c.getContext('2d');x.fillStyle='#c33';x.fillRect(0,0,8,8);return c.toDataURL('image/jpeg',.8)}})();
      const id=await PhotoDB.put(jpg), n=getNotes(); n[({K})(S,1)]={{memo:'옛 메모',photoIds:[id]}}; saveNotes(n);
      openExtraRec(S[1].ds,S[1].time,'{W}','','new'); await _xr.photosReady; const t={THUMBS}('xr-photos-area'), src=_xr.photos[0]===jpg;
      await saveExtraRec(); await {W8}; closeOverlays(); const after=getNotes()[({K})(S,1)];
      return [t, src, JSON.stringify(after)===JSON.stringify({{memo:'옛 메모',photoIds:[id]}})]}}""", S)
    check('[12/6d] 옛 0.18.5 회차 메모(memo+photoIds) → 기록 창 사진 칸에 보임, 그대로 저장하면 회차 메모 그대로', g == [1, True, True], g)

    # 7 내 일정 폼에서 작품 회차를 고르면 기록 칸 사진 칸이 같이 온다 — 내 일정 칸에 넣은 사진도 따라와 회차 메모로 저장
    h = await es(pg, f"""async(S)=>{{const $=id=>document.getElementById(id); await openCustomForm(S[2].ds); await ensureCatalog();
      _customPendingPhotos=[(()=>{{const c=document.createElement('canvas');c.width=c.height=8;const x=c.getContext('2d');x.fillStyle='#3c3';x.fillRect(0,0,8,8);return c.toDataURL('image/jpeg',.8)}})()]; renderCustomPhotosArea();
      $('cf-name').value='하셉'; cfNameInput(); await pickCfWork('{W}'); $('cf-time').value=''; renderCfSess();
      [...document.querySelectorAll('#cf-sess .chips button')].find(x=>x.textContent===S[2].time).click(); await {W8}; await _xr.photosReady;
      const row=$('xr-photo-row'); return [row.closest('#cf-rec-slot')!==null, row.offsetParent!==null, {THUMBS}('xr-photos-area')]}}""", S)
    await add_files('#xr-photo-file', RED)
    h2 = await es(pg, f"""async(S)=>{{await saveCustomEvent(); await {W8}; closeOverlays(); const n=await ({NOTE})(S,2); return [n.ids.length, n.alive, getCustom().length]}}""", S)
    check("[12/6d] 내 일정 폼 → 작품 회차 고르면 기록 칸에 사진 칸(내 일정 칸 사진 따라옴), 저장하면 그 회차 메모 사진", h == [True, True, 1] and h2 == [2, 2, 0], [h, h2])
    # 회차 고르기를 풀면 새로 넣은 사진은 내 일정 칸으로 돌아간다
    i = await es(pg, f"""async(S)=>{{const $=id=>document.getElementById(id); await openCustomForm(S[2].ds); await ensureCatalog(); _customPendingPhotos=[]; renderCustomPhotosArea();
      $('cf-name').value='하셉'; cfNameInput(); await pickCfWork('{W}'); $('cf-time').value=''; renderCfSess();
      const chip=()=>[...document.querySelectorAll('#cf-sess .chips button')].find(x=>x.textContent===S[2].time);
      chip().click(); await {W8}; await _xr.photosReady; const had=_xr.photos.length; _xr.photos.push(_xr.photos[0]+'#새'); chip().click(); await {W8};
      const r=[had, _customPendingPhotos.length, {THUMBS}('cf-photos-area')]; closeCustomForm(); closeOverlays(); return r}}""", S)
    check('[12/6d] 내 일정 폼: 회차 고르기를 풀면 새로 넣은 사진만 내 일정 칸으로(회차 메모 사진은 두고)', i == [2, 1, 1], i)

    # 8 '관람 메모' → '회차 메모': 날짜 창 버튼, 회차 자세히 이름표 / 스크린샷
    j = await es(pg, f"""async(S)=>{{await openDay(S[0].ds); await {W8};
      const acts=[...document.querySelectorAll('#sheet-content .ds-act')].map(x=>x.textContent.trim()); return acts}}""", S)
    await es(pg, "S=>openDay(S[2].ds)", S); await pg.wait_for_timeout(700)
    k = await es(pg, "[...document.querySelectorAll('#sheet-content .ds-act')].map(x=>x.textContent.trim())")
    await pg.screenshot(path=os.path.join(OUT, 'day_sheet_360.png'))
    await es(pg, "closeOverlays()")
    # 버튼만 보이게 — 메모·사진 없는 회차(S[1] 다음 회차)
    await es(pg, f"""(S)=>{{const n=getNotes(); delete n[({K})(S,1)]; saveNotes(n); openDay(S[1].ds)}}""", S); await pg.wait_for_timeout(700)
    kb = await es(pg, "[...document.querySelectorAll('#sheet-content .ds-act')].map(x=>x.textContent.trim())")
    await pg.screenshot(path=os.path.join(OUT, 'day_sheet_button_360.png'))
    await es(pg, "closeOverlays()")
    m = await es(pg, f"""async(S)=>{{openEvSess('{W}',S[0].ds,S[0].time,'',-1); await {W8};
      return [...document.querySelectorAll('#ev-sheet-body .ev-rec-hd')].map(x=>x.textContent.trim())}}""", S)
    await pg.screenshot(path=os.path.join(OUT, 'session_detail_360.png'))
    await es(pg, "closeEvSheet()")
    check("[12/6d] 이름 '회차 메모': 날짜 창 버튼(메모 없는 회차)·회차 자세히 이름표, '관람 메모' 없음",
          isinstance(kb, list) and '회차 메모' in kb and isinstance(m, list) and '회차 메모' in m and '관람 메모' not in (j or []) + (k or []) + kb + m, [j, k, kb, m])
    check('[12/6d] 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()

# 12/6e — 기록 창 메모 칸 아래 '회차 메모: …'(0.18.5 기록 창 메모가 회차 메모로 들어간 글), 날짜 창·회차 자세히 썸네일 → 사진 뷰어
async def fix1206e(b):
    pg, errs = await page(b)
    await pg.set_viewport_size({'width': 360, 'height': 780})
    W = 'show_hatshepsut2026'
    await es(pg, f"localStorage.setItem(HUB_NS+'apps', JSON.stringify([{HAT}]))")
    await pg.reload(); await settle(pg, 3000); await es(pg, "ensureCatalog()"); await settle(pg, 2500)
    S = await es(pg, f"""(()=>{{const ss=(schedules['{W}']||[]).filter(s=>s.date>todayStr&&s.time).sort((a,b)=>(a.date+a.time).localeCompare(b.date+b.time));
      const pick=[...new Set(ss.map(s=>s.date))].slice(0,3).map(d=>ss.find(s=>s.date===d)); return pick.map(s=>s&&({{ds:s.date,time:s.time}}))}})()""")
    if not isinstance(S, list) or len(S) < 3 or not all(S):
        check('[12/6e] 준비: 하트셉수트 앞으로 회차 셋', False, S); await pg.context.close(); return
    W8 = "new Promise(r=>setTimeout(r,350))"
    K = f"(S,i)=>noteKeyFor('{W}',S[i].ds,{{time:S[i].time}})"
    # 옛 0.18.5 모양: 표(p1·p2, 표 메모 없음) + 회차 메모(글 두 줄·꺾쇠 + 사진 5장). 내 일정(사진 2장)은 S[1]
    prep = await es(pg, f"""async(S)=>{{localStorage.setItem(HUB_NS+'rec_hatshepsut2026', JSON.stringify([
        {{id:'p1',date:S[0].ds,time:S[0].time,show:'하트셉수트',seatZone:'B',seatNumber:1,status:''}},
        {{id:'p2',date:S[0].ds,time:S[0].time,show:'하트셉수트',seatZone:'B',seatNumber:2,status:''}}]));
      const jpg=c=>{{const v=document.createElement('canvas');v.width=v.height=16;const x=v.getContext('2d');x.fillStyle=c;x.fillRect(0,0,16,16);return v.toDataURL('image/jpeg',.8)}};
      const ids=[]; for (const c of ['#c33','#3c3','#33c','#cc3','#3cc']) ids.push(await PhotoDB.put(jpg(c)));
      const cids=[]; for (const c of ['#939','#999']) cids.push(await PhotoDB.put(jpg(c)));
      const n={{}}; n[({K})(S,0)]={{memo:'옛 회차 메모\\n둘째 줄 <b>굵게</b>',photoIds:ids}}; saveNotes(n);
      saveCustom([{{id:'c1',date:S[1].ds,time:'11:00',name:'사진 일정',photoIds:cids}}]);
      window._T={{ids, cids}}; return ids.length}}""", S)
    if prep != 5:
        check('[12/6e] 준비: 옛 회차 메모·사진', False, prep); await pg.context.close(); return

    # 1 기록 창 메모 칸 아래 '회차 메모: …' — 이스케이프·줄바꿈 접기·두 줄 자르기·'›'
    a = await es(pg, f"""async(S)=>{{openExtraRec(S[0].ds,S[0].time,'{W}','','p1'); await _xr.photosReady; await {W8};
      const el=document.getElementById('xr-note'), t=el.querySelector('.xr-note-t'), cs=getComputedStyle(t);
      const memoRow=document.getElementById('xr-memo').closest('.form-row');
      return {{shown:!el.hidden&&el.offsetParent!==null, inMemoRow:memoRow.contains(el), text:t.textContent, bold:!!el.querySelector('b'),
        go:(el.querySelector('.xr-note-go')||{{}}).textContent, clamp:cs.webkitLineClamp, memo:document.getElementById('xr-memo').value}}}}""", S)
    check("[12/6e] 기록 창: 표 메모가 비어도 메모 칸 아래 '회차 메모: 옛 회차 메모 둘째 줄 <b>굵게</b>'(글 그대로·줄바꿈 접음)·'›'·두 줄까지",
          isinstance(a, dict) and a['shown'] and a['inMemoRow'] and a['text'] == '회차 메모: 옛 회차 메모 둘째 줄 <b>굵게</b>'
          and not a['bold'] and a['go'] == '›' and str(a['clamp']) == '2' and a['memo'] == '', a)
    await pg.screenshot(path=os.path.join(OUT, 'rec_note_line_360.png'))
    # 2 누르면 메모 창, ✕ 로 닫으면 기록 창 — 적던 값 그대로
    await es(pg, "document.getElementById('xr-memo').value='표 메모 적는 중'; document.getElementById('xr-zone').value='Z'")
    await pg.click('#xr-note'); await pg.wait_for_timeout(500)
    c = await es(pg, """(()=>({note:document.getElementById('ov-note').classList.contains('open'), rec:document.getElementById('ov-extra-rec').classList.contains('open'),
      val:document.getElementById('note-memo-input').value}))()""")
    await pg.click('#ov-note .custom-close'); await pg.wait_for_timeout(500)
    d = await es(pg, """async()=>{await _xr.photosReady; return {rec:document.getElementById('ov-extra-rec').classList.contains('open'), note:document.getElementById('ov-note').classList.contains('open'),
      day:document.getElementById('ov-detail').classList.contains('open'), memo:document.getElementById('xr-memo').value, zone:document.getElementById('xr-zone').value,
      photos:_xr.photos.length, rid:_xr.rid}}""")
    check('[12/6e] 회차 메모 줄 누르면 메모 창(그 글), ✕ 로 닫으면 기록 창으로 — 적던 표 메모·좌석 그대로',
          isinstance(c, dict) and c['note'] and not c['rec'] and c['val'] == '옛 회차 메모\n둘째 줄 <b>굵게</b>'
          and isinstance(d, dict) and d['rec'] and not d['note'] and not d['day'] and d['memo'] == '표 메모 적는 중' and d['zone'] == 'Z' and d['photos'] == 5 and d['rid'] == 'p1', [c, d])
    # 3 메모 창에서 고쳐 저장 → 기록 창으로(날짜 창 안 열림), 줄은 새 글, 사진 칸은 새 id 로 다시 읽음 → 기록 저장 후 사진 5장 다 살아 있음
    await pg.click('#xr-note'); await pg.wait_for_timeout(500)
    e = await es(pg, f"""async(S)=>{{document.getElementById('note-memo-input').value='새 회차 메모'; await saveNoteForm(); await {W8}; await _xr.photosReady;
      const r={{rec:document.getElementById('ov-extra-rec').classList.contains('open'), day:document.getElementById('ov-detail').classList.contains('open'),
        line:document.querySelector('#xr-note .xr-note-t').textContent, memo:document.getElementById('xr-memo').value,
        same:JSON.stringify(_xr.photoOrig.map(p=>p.id))===JSON.stringify(getNotes()[({K})(S,0)].photoIds)}};
      await saveExtraRec(); await {W8}; closeOverlays();
      const n=getNotes()[({K})(S,0)], m=await PhotoDB.getMany(n.photoIds), rec=extraRecords(recKeyOf('{W}')).find(x=>x.id==='p1');
      return {{...r, noteMemo:n.memo, alive:n.photoIds.filter(x=>m[x]).length, recMemo:rec.memo, zone:rec.seatZone}}}}""", S)
    check("[12/6e] 메모 창에서 저장 → 기록 창으로(날짜 창 X)·줄은 '새 회차 메모'·적던 값 그대로, 기록 저장하면 표 메모·회차 메모·사진 5장 모두 그대로",
          isinstance(e, dict) and e['rec'] and not e['day'] and e['line'] == '회차 메모: 새 회차 메모' and e['memo'] == '표 메모 적는 중' and e['same']
          and e['noteMemo'] == '새 회차 메모' and e['alive'] == 5 and e['recMemo'] == '표 메모 적는 중' and e['zone'] == 'Z', e)
    # 4 표 메모가 있어도 보이고, 회차 메모 글이 없는 회차는 줄 없음
    f = await es(pg, f"""async(S)=>{{openExtraRec(S[0].ds,S[0].time,'{W}','','p2'); const a=!document.getElementById('xr-note').hidden; closeExtraRec();
      openExtraRec(S[0].ds,S[0].time,'{W}','','p1'); const b=!document.getElementById('xr-note').hidden&&document.getElementById('xr-memo').value!==''; closeExtraRec();
      openExtraRec(S[1].ds,S[1].time,'{W}','','new'); const c=document.getElementById('xr-note').hidden; closeExtraRec(); closeOverlays(); return [a,b,c]}}""", S)
    check('[12/6e] 같은 회차 다른 표에도·표 메모가 있어도 회차 메모 줄, 회차 메모 없는 회차는 줄 없음', f == [True, True, True], f)

    # 5 날짜 창: 썸네일 3장 + 셋째 장 '+2', 썸네일 → 뷰어(그 사진부터·5장), 닫으면 날짜 창 그대로 / 글 → 메모 창
    await es(pg, "S=>openDay(S[0].ds)", S); await pg.wait_for_timeout(800)
    g = await es(pg, """(()=>{const m=document.querySelector('#sheet-content .ds-memo'); if(!m) return 'no memo';
      const ph=[...m.querySelectorAll('.ds-ph')]; return {n:ph.length, more:ph.map(x=>(x.querySelector('.ds-ph-more')||{}).textContent||'')}})()""")
    await pg.screenshot(path=os.path.join(OUT, 'day_thumbs_360.png'))
    res = []
    for i in (1, 2):
        await pg.click(f'#sheet-content .ds-memo .ds-ph >> nth={i}'); await pg.wait_for_timeout(400)
        res.append(await es(pg, """(()=>({pv:document.getElementById('ov-photo-view').classList.contains('open'), idx:_pvIdx, len:_pvPhotos.length,
          note:document.getElementById('ov-note').classList.contains('open'), cnt:document.getElementById('pv-counter').textContent}))()"""))
        if i == 2: await pg.screenshot(path=os.path.join(OUT, 'viewer_from_more_360.png'))
        await pg.click('#ov-photo-view .pv-close'); await pg.wait_for_timeout(300)
        res.append(await es(pg, "document.getElementById('ov-detail').classList.contains('open')"))
    await pg.click('#sheet-content .ds-memo p'); await pg.wait_for_timeout(500)
    h = await es(pg, "(()=>{const r=[document.getElementById('ov-note').classList.contains('open'), document.getElementById('ov-photo-view').classList.contains('open')]; closeNoteForm(); return r})()")
    check("[12/6e] 날짜 창 회차 메모: 썸네일 3장·셋째 장 '+2'", isinstance(g, dict) and g['n'] == 3 and g['more'] == ['', '', '+2'], g)
    check("[12/6e] 날짜 창: 둘째 썸네일 → 뷰어 2/5(메모 창 X), '+2' → 뷰어 3/5, 닫으면 날짜 창 그대로 / 글 → 메모 창",
          len(res) == 4 and res[0] == {'pv': True, 'idx': 1, 'len': 5, 'note': False, 'cnt': '2 / 5'} and res[1] is True
          and res[2] == {'pv': True, 'idx': 2, 'len': 5, 'note': False, 'cnt': '3 / 5'} and res[3] is True and h == [True, False], [res, h])
    # 6 내 일정 사진: 썸네일 → 뷰어, 줄 → 내 일정 폼
    await es(pg, "S=>{closeOverlays(); openDay(S[1].ds)}", S); await pg.wait_for_timeout(800)
    await pg.click('#sheet-content .session-row:has(.ds-ph) .ds-ph >> nth=1'); await pg.wait_for_timeout(400)
    i1 = await es(pg, "(()=>({pv:document.getElementById('ov-photo-view').classList.contains('open'), idx:_pvIdx, len:_pvPhotos.length, cf:document.getElementById('ov-custom').classList.contains('open')}))()")
    await pg.click('#ov-photo-view .pv-close'); await pg.wait_for_timeout(300)
    i2 = await es(pg, """async()=>{const det=document.getElementById('ov-detail').classList.contains('open'); const m=[...document.querySelectorAll('#sheet-content .ds-memo')].find(x=>x.querySelector('.ds-ph'));
      m.click(); await new Promise(r=>setTimeout(r,500)); const cf=document.getElementById('ov-custom').classList.contains('open'); closeCustomForm(); closeOverlays(); return [det, cf]}""")
    check('[12/6e] 날짜 창 내 일정 사진: 썸네일 → 뷰어 2/2(폼 X), 닫으면 날짜 창, 줄 → 내 일정 폼',
          i1 == {'pv': True, 'idx': 1, 'len': 2, 'cf': False} and i2 == [True, True], [i1, i2])
    # 7 회차 자세히: '사진 n장' 대신 같은 썸네일(사진 채워짐), 썸네일 → 뷰어, 닫으면 회차 자세히 / 글 → 메모 창
    await es(pg, f"S=>openEvSess('{W}',S[0].ds,S[0].time,'',-1)", S); await pg.wait_for_timeout(700)
    j = await es(pg, """(()=>{const m=document.querySelector('#ev-sheet-body .ev-memo'); if(!m) return 'no memo'; const ph=[...m.querySelectorAll('.ds-ph')];
      return {n:ph.length, filled:ph.filter(x=>x.querySelector('img').src.startsWith('data:')).length, more:(m.querySelector('.ds-ph-more')||{}).textContent, old:!!m.querySelector('.ev-memo-ph')}})()""")
    await pg.screenshot(path=os.path.join(OUT, 'session_detail_thumbs_360.png'))
    await pg.click('#ev-sheet-body .ev-memo .ds-ph >> nth=0'); await pg.wait_for_timeout(500)
    j1 = await es(pg, "(()=>({pv:document.getElementById('ov-photo-view').classList.contains('open'), idx:_pvIdx, len:_pvPhotos.length, note:document.getElementById('ov-note').classList.contains('open')}))()")
    await pg.click('#ov-photo-view .pv-close'); await pg.wait_for_timeout(300)
    j2 = await es(pg, "document.getElementById('ov-ev').classList.contains('open')")
    await pg.click('#ev-sheet-body .ev-memo p'); await pg.wait_for_timeout(500)
    j3 = await es(pg, "(()=>{const r=document.getElementById('ov-note').classList.contains('open'); closeNoteForm(); return [r, document.getElementById('ov-ev').classList.contains('open')]})()")
    check("[12/6e] 회차 자세히: 썸네일 3장(사진 채움)·'+2', 첫 썸네일 → 뷰어 1/5, 닫으면 회차 자세히 / 글 → 메모 창 → 닫으면 회차 자세히",
          isinstance(j, dict) and j['n'] == 3 and j['filled'] == 3 and j['more'] == '+2' and not j['old']
          and j1 == {'pv': True, 'idx': 0, 'len': 5, 'note': False} and j2 is True and j3 == [True, True], [j, j1, j2, j3])
    check('[12/6e] 페이지 오류 없음', not errs, errs[:3])
    await pg.context.close()


SECTIONS = (bugs, records, weekstart, monthedge, tabfold, actorworks, showdiff, fixes, day1204, fix1205, fix1205b, cform1205, evsplit1205, fix1205d, fix1206, fix1206b, fix1206c, fix1206d, fix1206e)


async def main():
    pwkit.list_and_exit([f.__name__ for f in SECTIONS])
    async with async_playwright() as p:
        b = await p.chromium.launch(channel='chrome')
        only = pwkit.wanted() or [x for x in os.environ.get('RV_ONLY', '').split(',') if x]   # 예: --only fixes / RV_ONLY=fixes — 몇 개만 다시 돌릴 때
        for f in SECTIONS:
            if only and f.__name__ not in only: continue
            try: await f(b)
            except Exception as ex: check(f'{f.__name__} 실행', False, str(ex).splitlines()[0][:200])
        await b.close()
    n = sum(1 for _, ok, _ in R if ok)
    print(f'\nSUMMARY {n} / {len(R)}')
    for name, ok, info in R:
        if not ok: print('  FAIL', name)


asyncio.run(main())
