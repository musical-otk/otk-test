# mu:di 허브 — 요청별 기능 검사 (2026-11-10~11 요청분). 실행: python _tests/pw_features.py <스크린샷 폴더>
# 로컬 서버가 먼저 떠 있어야 한다: D:\workspace 에서 python -m http.server 8765 --bind 127.0.0.1
import sys, os, re, asyncio, json
from playwright.async_api import async_playwright
import pwkit
from pwkit import settle   # 고정 잠 대신: 요청이 다 끝나고 조용해질 때까지(길어도 원래 시간)
OUT = pwkit.out_dir()   # 인자 없으면 %TEMP%\mudi-tests\<시각>_<파일>\ (저장소 밖)
BASE = os.environ.get('OTK_BASE', 'http://127.0.0.1:8765/otk-test/')  # 워크트리 검사: OTK_BASE=http://127.0.0.1:8765/<폴더>/
R = []
def check(name, ok, info=''):
    R.append((name, bool(ok), info)); print(('PASS ' if ok else 'FAIL ') + name + (f'  [{info}]' if info else ''))

# 찾기 카드에서 작은 달력(.mycal) 밖의 목록 줄·지난 회차 줄·작품 묶음 머리·배역 표 이벤트 행 수 — 달력 모드(12/1)엔 0
NOLIST = "[...document.querySelectorAll('#srch-results .srch-sess > .srch-row, #srch-results .srch-list-hd, #srch-results .ml-run, #srch-results .srch-ev-row')].filter(x=>!x.closest('.mycal')).length"


async def page(b, touch=False, seen=True):
    ctx = await b.new_context(viewport={'width': 390, 'height': 844}, has_touch=touch, is_mobile=touch)
    await pwkit.netcache(ctx)   # github 데이터는 하루짜리 로컬 캐시에서
    if seen: await pwkit.seen_whatsnew(ctx)   # '이번에 바뀐 점' 창은 본 것으로 (pwkit) — whatsnew1207 만 끈다
    pg = await ctx.new_page(); pwkit.track(pg)
    errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.on('dialog', lambda d: asyncio.ensure_future(d.accept()))
    await pg.goto(BASE); await settle(pg, 1500)
    return pg, errs


# ── 구역: 달력·찾기·내 일정 등 (첫 페이지) ──
async def basic(b):
    if True:
        pg, errs = await page(b, touch=True)
        ev = pg.evaluate
        lab = lambda: ev("document.getElementById('cal-month-label').textContent")

        # ── 달력 ──
        check('달력 버튼 순서 [전체 회차][내 기록]', await ev(
            "[...document.querySelectorAll('.cal-seg .seg-mode .seg-btn, .cal-seg > .seg-btn')].map(b=>b.id).join(',')") == 'seg-all,seg-mine,seg-filter')
        async def swipe(id, x1, x2, y1=500, y2=500):
            await ev("""([id,x1,x2,y1,y2])=>{const el=document.getElementById(id);const mk=(x,y)=>new Touch({identifier:1,target:el,clientX:x,clientY:y});
              el.dispatchEvent(new TouchEvent('touchstart',{touches:[mk(x1,y1)],changedTouches:[mk(x1,y1)],bubbles:true}));
              el.dispatchEvent(new TouchEvent('touchend',{touches:[],changedTouches:[mk(x2,y2)],bubbles:true}));}""", [id, x1, x2, y1, y2])
            await pg.wait_for_timeout(300)
        m0 = await lab(); await swipe('cal-grid', 300, 100); m1 = await lab(); await swipe('cal-grid', 100, 300)
        check('스와이프 왼쪽 → 다음 달, 오른쪽 → 돌아옴', m1 != m0 and await lab() == m0, f'{m0}→{m1}')
        await swipe('cal-grid', 200, 230, 300, 600)
        check('세로로 밀면 안 넘어감', await lab() == m0)
        await ev("setCalView('week')"); await pg.wait_for_timeout(200); w0 = await lab(); await swipe('cal-week', 300, 100)
        check('주간 스와이프는 한 주', await lab() != w0); await ev("setCalView('month')")
        await pg.click('.cal-nav .nav-btn >> nth=1'); await pg.wait_for_timeout(60)
        check('‹ › 누르면 미끄러지는 효과', await ev("getComputedStyle(document.getElementById('cal-grid')).transform") != 'none')
        check('미끄러질 때 가로 스크롤 안 생김', await ev("document.documentElement.scrollWidth") <= 390)
        await pg.wait_for_timeout(400); await pg.click('.cal-nav .nav-btn >> nth=0')
        # 소스 문자열 확인 — 코드가 hub/*.js 로 나뉘어(0.19.0o) 페이지 HTML 과 hub 스크립트를 합쳐 읽는다
        src = await ev("""(async()=>document.documentElement.innerHTML+(await Promise.all([...document.querySelectorAll('script[src]')]
          .map(s=>fetch(s.src).then(r=>r.text())))).join('\\n'))()""")
        check('눈금 안내 문구', '날짜를 눌러 확인해 주세요' in src)

        # ── 사진만 있는 회차 ──
        await ev("heartWork('show_mahagonny2026')"); await settle(pg, 2500)
        await ev("""(()=>{const s=schedules['show_mahagonny2026'].find(r=>r.date>=todayStr);window._t=s;
          const n=getNotes();n[noteKeyFor('show_mahagonny2026',s.date,s)]={memo:'',photoIds:[999999]};saveNotes(n);
          currentYear=+s.date.slice(0,4);currentMonth=+s.date.slice(5,7)-1;renderCalendar();})()""")
        check('사진만 있는 회차는 칠하지 않음·사진 점 없음', await ev(
            "!document.querySelector('#cal-grid .sess-card-pic') && ![...document.querySelectorAll('#cal-grid .sess-card')].some(c=>c.textContent.includes(sessName(getApps().find(a=>a.id==='show_mahagonny2026'),_t)) && c.textContent.includes(fmtTime(_t.time)))"))

        # ── 날짜 상세 이벤트 · 이벤트 설명 ──
        await ev("openDay('2026-11-11')"); await pg.wait_for_timeout(500)
        if await ev("!!document.querySelector('#ov-detail .ev-tap')"):
            await pg.click('#ov-detail .ev-tap >> nth=0'); await pg.wait_for_timeout(300)
            check('날짜 상세 이벤트 → 이벤트 창', await ev("document.getElementById('ov-ev').classList.contains('open')"))
            await ev("closeEvSheet();closeOverlays()")
        else:
            check('날짜 상세 이벤트 → 이벤트 창 (11/11 마하고니 이벤트 필요)', False, '이벤트 없음')
        d = await ev("evDescLines('적립. 분할 불가(단 새 카드 가능). 운영 시간 내에만 — 시작 전 / 종료 후. M4. 노래 · <이끼숲>')")
        check('이벤트 설명 줄바꿈(문장 끝·—·/), 숫자 뒤 점은 그대로', d.count('\n') == 5 and 'M4. 노래' in d, d.replace('\n', '⏎'))
        check('설명 속 꺾쇠가 보이게', '&lt;이끼숲&gt;' in d)
        sh = await ev("['재관람카드 스페셜 더블 적립','2차 스페셜 커튼콜 위크','럭키드로우 & 막공 무대인사','하이터치 배웅회','관객과의 대화','쿠폰팩 증정 위크','멜로디카드 증정','2차 페어 폴라로이드 증정 데이','프로필 폴라로이드 데이','페어 폴라데이','전관 회차','셀카 포토카드 증정 위크'].map(evShort)")
        check('이벤트 줄임말(내 달력용)', sh == ['덥적', '2차 스콜', '럭드 & 막공 무인', '배웅회', '관대', '쿠폰팩', '멜로디카드', '2차 페폴데', '프로필 폴데', '페폴데', '전관', '셀포'], sh)
        n = await ev("getNotes()"); await ev("unheartWork('show_mahagonny2026')")

        # ── 찾기 ──
        await ev("openSearch()"); await settle(pg, 4000); await ev("renderSearch()"); await pg.wait_for_timeout(300)
        secs = await pg.eval_on_selector_all('#srch-results .flt-sec', 'e=>e.map(x=>x.textContent)')
        check('찾기 목록: 공연 중 / 공연 예정', any(s.startswith('공연 중') for s in secs) and any(s.startswith('공연 예정') for s in secs), secs)
        await ev("pickSearch('work','show_mahagonny2026')"); await pg.wait_for_timeout(400)
        cnt = lambda: ev("document.querySelectorAll('.srch-sess .srch-row').length")
        c0 = await cnt(); await pg.click('.srch-past-btns button >> nth=0'); await pg.wait_for_timeout(200); c1 = await cnt()
        await pg.click('.srch-past-btns button >> nth=0'); await pg.wait_for_timeout(200); c2 = await cnt()
        check('지난 회차 10개씩 펼치기', c1 == c0 + 10 and c2 == c1 + 10, f'{c0}→{c1}→{c2}')
        await pg.click('.srch-past-btns button:has-text("접기")'); await pg.wait_for_timeout(200)
        check('지난 회차 접기', await cnt() == c0)
        await ev("backSearch ? backSearch() : 0"); await ev("""(()=>{const g=getAttended;getAttended=()=>{const a={...g()};
          a['2099-01-01']=Array.from({length:12},()=>({appId:'show_turing2026',date:'2099-01-01',time:'20:00'}));return a;}})()""")
        await ev("document.getElementById('srch-q').value='';_srchSel=null;renderSearch()"); await pg.wait_for_timeout(300)
        check('예매 수 오른쪽 정렬·두 칸 폭', await ev(
            "(()=>{const e=document.querySelector('.flt-hit-bk .n');return !!e && getComputedStyle(e).minWidth!=='0px' && getComputedStyle(e.parentNode).marginLeft!=='0px'})()"))
        await ev("closeSearch()")

        # ── 찾기 작품 상세 '내 달력' ──
        await ev("openSearch()"); await settle(pg, 1500)
        await ev("""(()=>{const g=getAttended;window._g=g;const s=rowsOf(catalog('all').works.find(w=>w.id==='show_mahagonny2026')).find(r=>r.date>=todayStr);
          window._ds=s.date;getAttended=()=>{const a={...g()};a[s.date]=[{appId:'show_turing2026',date:s.date,time:'20:00'}];return a;}})()""")
        await ev("pickSearch('work','show_mahagonny2026')"); await pg.wait_for_timeout(300)
        check("내 달력: 처음엔 꺼짐('목록'), 목록 머리줄 안 '내 일정' 칩(꺼짐) + 알약 둘", await ev("!document.querySelector('.mycal') && document.querySelectorAll('.srch-list-hd .mc-seg button').length===2 && document.querySelector('.mc-seg button.on')?.textContent.trim()==='목록' && !!document.querySelector('.srch-list-hd .mc-mine:not(.on)')"))
        await pg.click('.mc-mine'); await pg.click('.mc-seg button >> nth=1'); await pg.wait_for_timeout(300)   # 12/1: 내 일정 칩 켜고 달력
        # 11/30 시안 E1: 회차 날 = 진한 숫자, 회차 없는 날 = 칸째 흐림, 이모지는 내 것만(표 없는 회차엔 없음)
        check('내 달력: 회차 날은 진한 숫자(표 없으면 이모지 없음), 회차 없는 날은 흐림', await ev("(()=>{const c=[...document.querySelectorAll('.mycal .mc-day')]; const op=x=>+getComputedStyle(x.querySelector('.mc-n')).opacity; const on=c.filter(x=>x.classList.contains('on')), off=c.filter(x=>!x.classList.contains('on')&&!x.classList.contains('today')); return on.length>0 && off.length>0 && on.every(x=>op(x)===1) && off.every(x=>op(x)===1&&getComputedStyle(x.querySelector('.mc-n')).fontWeight==='400') && on.filter(x=>x.dataset.ds!==_ds).every(x=>!x.querySelector('.mc-r i'))})()"))
        check('내 달력: 내 일정(다른 작품 표) 있는 날에 그 작품 아이콘(컬러)', await ev("(()=>{const c=document.querySelector('.mycal .mc-day[data-ds=\"'+_ds+'\"]'), ic=catalog('all').works.find(w=>w.id==='show_turing2026').icon; const i=c&&[...c.querySelectorAll('.mc-r i')].find(x=>x.textContent.includes(ic)); return !!i && !i.classList.contains('g') && getComputedStyle(i).filter==='none'})()"))
        await ev("myCalPick(_ds)"); await pg.wait_for_timeout(300)
        await pg.screenshot(path=os.path.join(OUT, 'mycal.png'))
        # 12/1: 달력 모드엔 아래 목록이 없다(목록은 '목록' 모드에서만)
        check('내 달력: 날짜 누르면 달력 상자 안 그날 상자(내 일정·회차 캐스팅), 달력 모드라 아래 목록 없음', await ev("!!document.querySelector('.mycal .mg-day') && !!document.querySelector('.mycal .mg-row.mine') && !!document.querySelector('.mycal .mg-row:not(.mine) .mg-b') && " + NOLIST + "===0"))
        await pg.click('.mg-row.mine >> nth=0'); await pg.wait_for_timeout(400)
        check('내 달력: 내 일정 줄 누르면 그 회차만(날짜 상세 아님)', await ev("document.getElementById('ov-ev').classList.contains('open') && !document.getElementById('ov-detail').classList.contains('open')"))
        await ev("closeEvSheet()")
        await ev("""(()=>{const w=catalog('all').works.find(x=>x.id==='show_mahagonny2026'),rows=rowsOf(w);
          const day=rows.filter(r=>r.date===_ds).flatMap(r=>getActorFields(r).map(k=>r[k]));
          const n=rows.flatMap(r=>getActorFields(r).map(k=>r[k])).find(x=>x&&!day.includes(x));_srchActors.add(n);renderSearch();})()""")
        check('내 달력: 배우 필터에 안 맞는 그날 회차는 그날 상자에서 빠지고 내 일정은 남음', await ev("document.querySelectorAll('.mycal .mg-row:not(.mine)').length===0 && document.querySelectorAll('.mycal .mg-row.mine').length>0 && !document.querySelector('.mycal .mc-day[data-ds=\"'+_ds+'\"]').classList.contains('on')"))
        await ev("_srchActors.clear();renderSearch()")
        await ev("pickSearch('work','show_turing2026')"); await pg.wait_for_timeout(300)
        check('내 달력: 다른 작품에서도 펼친 채', await ev("!!document.querySelector('.mycal')"))
        await ev("localStorage.removeItem(MYCAL_KEY); localStorage.removeItem(MYMINE_KEY); getAttended=_g; closeSearch()")

        # ── 관심함 ON/OFF ──
        await ev("heartWork('show_turing2026')"); await settle(pg, 2000)
        await ev("openHearts()"); await pg.wait_for_timeout(400)
        btn = '.hp-sw >> nth=0'   # 12/5 ON/OFF 알약 → 스위치(aria-checked)
        t0 = await pg.get_attribute(btn, 'aria-checked'); await pg.click(btn); await pg.wait_for_timeout(200)
        t1 = await pg.get_attribute(btn, 'aria-checked'); await pg.click(btn); await pg.wait_for_timeout(200); t2 = await pg.get_attribute(btn, 'aria-checked')
        check('관심함 ON/OFF 토글', (t0, t1, t2) == ('true', 'false', 'true'), f'{t0} {t1} {t2}')
        check('같은 값이면 자동으로 되돌림(저장 없음)', await ev("Object.keys(getVisibility()).length") == 0)
        check('막공 3일 뒤 자동 OFF (3일째까지는 보임)', await ev("""(()=>{const o=schedules['show_turing2026'];const ago=n=>{const d=new Date(todayStr+'T00:00:00');d.setDate(d.getDate()-n);return ymd(d)};
          const at=n=>{schedules['show_turing2026']=[{date:ago(n),time:'20:00'}];return autoHidden('show_turing2026')};
          const r=[at(3),at(4)];schedules['show_turing2026']=o;return r[0]===false&&r[1]===true})()"""))
        await ev("closeHearts();unheartWork('show_turing2026')")
        # ── 공연 정보 새로 받기: 새 회차가 많으면 기간으로 ──
        await ev("""localStorage.setItem(DIFF_KEY, JSON.stringify({at:Date.now(), works:[{id:'x',name:'가상',icon:'🎭',
          added:Array.from({length:12},(_,i)=>'2026-12-'+String(10+i).padStart(2,'0')+' 20:00'),gone:[],cast:[],ev:[]}]}));openSettings();""")
        await pg.wait_for_timeout(300)
        check('새 회차가 많으면 기간으로(12/10~12/21 · 12회차 — 기간은 붙여 쓰기, 12/6 B10)', '12/10~12/21 · 12회차' in await ev("document.getElementById('set-diff').innerText"))
        await ev("localStorage.removeItem(DIFF_KEY);closeSettings()")
        # ── 바뀐 점: ♥ 작품만 펼치고 나머지는 '다른 작품 N개'로 접음(12/4) ──
        await ev("heartWork('show_turing2026')"); await pg.wait_for_timeout(300)
        fold = await ev("""(()=>{const H='show_turing2026'; const mk=(id,n)=>({id,name:n,icon:'🎭',added:['2026-12-10 20:00'],gone:[],cast:[],ev:[]});
          localStorage.setItem(DIFF_KEY, JSON.stringify({at:Date.now(), works:[mk('o1','다른1'),mk(H,'내작품'),mk('o2','다른2')]})); openSettings();
          const b=document.getElementById('set-diff'), d=b.querySelector('details.sd-more'), top=[...b.children].filter(x=>x.classList.contains('sd-work'));
          return [!!H, top.length===1 && top[0].textContent.includes('내작품'), !!d && !d.open, !!d && d.querySelectorAll('.sd-work').length===2 && d.querySelector('summary').textContent.includes('다른 작품 2개')]})()""")
        check("바뀐 점: ♥ 작품만 펼치고 나머지는 '다른 작품 N개' 접힘", fold == [True, True, True, True], fold)
        await ev("localStorage.removeItem(DIFF_KEY);closeSettings();unheartWork('show_turing2026')")

        # ── 내 일정: 공연/기타, 아이콘, 기간 ──
        await ev("openCustomForm('2026-12-02')"); await pg.wait_for_timeout(300)
        await pg.click('#cf-k-etc'); await pg.fill('#cf-name', '출장')
        await pg.click('#cf-icons button >> nth=0')
        check('내 일정: 기본은 하루(끝나는 날 칸 숨김)', await ev("document.getElementById('cf-end-wrap').hidden"))
        await pg.click('#cf-multi'); await pg.fill('#cf-end', '2026-12-04')
        await pg.screenshot(path=os.path.join(OUT, 'custom_form.png'))
        await ev("saveCustomEvent()"); await pg.wait_for_timeout(300)
        await ev("openCustomForm('2026-12-05')"); await pg.wait_for_timeout(300)
        await pg.fill('#cf-name', '지방 공연'); await pg.fill('#cf-seat-zone', 'C'); await pg.fill('#cf-seat-num', '7')
        await ev("saveCustomEvent()"); await pg.wait_for_timeout(300)
        got = await ev("getCustom().slice(-2).map(e=>[e.kind,e.icon||'',e.endDate||'',e.seatZone||'',e.seatNumber??''])")
        check('내 일정: 기타(아이콘·기간)와 공연(좌석) 저장', got == [['etc', '✈️', '2026-12-04', '', ''], ['show', '', '', 'C', 7]], got)
        check('내 일정: 기간 일정은 사이 날마다 걸림', await ev("['2026-12-02','2026-12-03','2026-12-04'].every(d=>customOn(getCustom(),d).some(e=>e.name==='출장')) && !customOn(getCustom(),'2026-12-05').some(e=>e.name==='출장')"))
        check('내 일정: 내 달력 아이콘(✈️·🎭)', await ev("myDayItems('2026-12-03').some(x=>x.icon==='✈️') && myDayItems('2026-12-05').some(x=>x.icon==='🎭')"))
        await ev("openCustomForm('2026-12-02', getCustom().slice(-2)[0].id)"); await pg.wait_for_timeout(300)
        await ev("currentYear=2026;currentMonth=11;setCalView('month');renderCalendar()"); await pg.wait_for_timeout(200)
        cards = await ev("[...document.querySelectorAll('#cal-grid .sess-card')].map(c=>c.textContent.replace(/\s+/g,' ').trim())")
        check('달력: 공연 일정은 이모지 없이, 기타는 이름 앞 아이콘', any('✈️ 출장' in c for c in cards) and any('지방 공연' in c and '🎭' not in c for c in cards), cards[:4])
        check('내 일정: 고치기 창에 종류·아이콘·끝날 다시 채움', await ev("document.getElementById('ov-custom').dataset.kind==='etc' && document.getElementById('cf-end').value==='2026-12-04' && _cfIcon==='✈️'"))
        await ev("closeCustomForm(); saveCustom(getCustom().slice(0,-2)); renderCalendar()")
        await ev("openSearch()"); await pg.fill('#srch-q', '페이티드'); await ev("renderSearch()"); await pg.wait_for_timeout(300)
        check('찾기: 영어 제목 작품을 한글로도 찾음 (페이티드 → FATED)', 'FATED' in ' '.join(await ev("[...document.querySelectorAll('.flt-hit-name')].map(e=>e.textContent)")))
        # 날짜 찾기에서 줄을 누르면 그 작품 그 회차 — 내 날짜 상세가 열려 예매한 작품만 보였다 (11/25)
        await pg.fill('#srch-q', '12/9'); await ev("renderSearch()"); await pg.wait_for_timeout(300)
        check('찾기: 날짜 결과에 그 회차 이벤트 이름도', await ev("""(()=>{const ds=parseQueryDate('12/9');const want=catalog('all').works.some(w=>rowsOf(w).some(s=>s.date===ds&&eventsOf(w).some(e=>e.name&&evAt(e,ds,s.time))));
          return !want || document.querySelectorAll('.srch-row .srch-ev').length>0})()"""))
        dr = await ev("""(()=>{const rows=[...document.querySelectorAll('.srch-row')].filter(r=>r.querySelector('.srch-name'));
          const r=rows[rows.length-1]; if(!r) return null; const nm=r.querySelector('.srch-name').textContent.trim(); r.click();
          const t=document.getElementById('ev-sheet-title'); return [nm, t ? t.textContent : document.getElementById('ev-sheet-body').innerHTML.slice(0,80)];})()""")
        check('찾기: 날짜 결과 줄 → 그 작품 회차 창', bool(dr) and dr[0].split(' ',1)[-1][:4] in dr[1], dr)
        await ev("closeEvSheet && closeEvSheet()")
        await pg.fill('#srch-q', '커튼콜'); await ev("renderSearch()"); await pg.wait_for_timeout(300)
        evn =await ev("_evGroups.length")
        # 특정 작품 이름은 묻지 않는다 — 그 작품 이벤트가 끝나면 데이터 따라 깨졌다(마하고니, 11/23)
        check('찾기: 이벤트는 개수 제한 없이 전부 (커튼콜 → 12개 넘게)', evn > 12, evn)
        # 동명이인(people.json) — 작품마다 다른 사람으로 받고, 캐스팅 줄엔 꼬리표 없이 (11/23)
        hm = await ev("(async()=>{await ensureCatalog(); const c=(_catalogRows['show_choirofman2026']||schedules['show_choirofman2026']||[]).flatMap(Object.values), k=(_catalogRows['show_shootthecrow2026']||schedules['show_shootthecrow2026']||[]).flatMap(Object.values); const s=(_catalogRows['show_shootthecrow2026']||[]).find(r=>Object.values(r).includes('김도현#2')); return [c.includes('김도현#1'), k.includes('김도현#2'), !c.includes('김도현') && !k.includes('김도현'), s ? castHtml({id:'show_shootthecrow2026'}, s).includes('김도현') && !castHtml({id:'show_shootthecrow2026'}, s).includes('#') && !castHtml({id:'show_shootthecrow2026'}, s).includes('슛 더 크로우') : false]})()")
        check('동명이인: 김도현 두 사람으로 나뉘고 캐스팅 줄엔 이름만', all(hm), hm)
        lb = await ev("[actorLabel('김도현#1'), actorLabel('김도현#2')]")
        check('동명이인: 이름 옆은 그 사람의 가장 최근 작품', lb == ['김도현 · 콰이어 오브 맨', '김도현 · 슛 더 크로우'], lb)
        rc = await ev("""(async()=>{await ensureCatalog(); const keep=localStorage.getItem(RECENT_Q_KEY); localStorage.setItem(RECENT_Q_KEY, JSON.stringify(['옛글자']));
          const w=catalog('all').works.find(w=>w.fullName&&w.fullName!==w.name)||catalog('all').works[0];
          const q=document.getElementById('srch-q'); q.value=w.name.slice(0,2); renderSearch(); pickSearch('work', w.id); backSearch(); q.value=''; renderSearch();
          const chips=[...document.querySelectorAll('.srch-recent .srch-chip')].map(c=>c.firstChild.textContent);
          document.querySelector('.srch-recent .srch-chip').click(); const opened=_srchSel&&_srchSel.key===w.id;
          if(keep) localStorage.setItem(RECENT_Q_KEY,keep); else localStorage.removeItem(RECENT_Q_KEY); backSearch();
          return [chips[0]===(w.icon?w.icon+' ':'')+(w.fullName||w.name), chips[1]==='옛글자', chips.length, opened]})()""")
        check('최근 검색: 친 글자 말고 누른 작품 이름, 누르면 바로 열림, 옛 기록 유지', rc == [True, True, 2, True], rc)
        mc = await ev("""(async()=>{await ensureCatalog(); const acts=new Map(); catalog('all').works.forEach(w=>rowsOf(w).forEach(s=>{if(s.date<todayStr)return; getActorFields(s).forEach(k=>{const n=s[k]; if(!n)return; if(!acts.has(n))acts.set(n,new Set()); acts.get(n).add(w.id)})}));
          const n=[...acts.entries()].find(([n,ws])=>ws.size>1); if(!n) return 'no-actor';
          const keep=localStorage.getItem(MYCAL_KEY); localStorage.setItem(MYCAL_KEY,'cmp'); localStorage.setItem(MYMINE_KEY,'1'); pickSearch('actor', n[0]);
          const hasCal=!!document.querySelector('.mycal.cmp'), btn=document.querySelector('.mc-mine.on[aria-pressed="true"]')?.textContent.trim()==='내 일정' && document.querySelector('.mc-seg button.on')?.textContent.trim()==='달력';
          const on=document.querySelector('.mc-day.on'); if(on) on.click();
          const lines=on?document.querySelectorAll('.mycal .mg-day .mg-row:not(.mine)').length:0;   // 12/1: 달력 모드엔 목록이 없어 그날 상자 회차 줄로
          if(keep) localStorage.setItem(MYCAL_KEY,keep); else localStorage.removeItem(MYCAL_KEY); localStorage.removeItem(MYMINE_KEY); backSearch();
          return [btn, hasCal, !!on, lines>0]})()""")
        check('배우 찾기에도 내 일정과 비교(여러 작품 회차)', mc == [True, True, True, True], mc)
        xs = await ev("(()=>{const q=document.getElementById('srch-q'), b=document.querySelector('#home-search .hs-close'); q.value='김'; b.click(); const r=[q.value==='', !document.getElementById('home-search').hidden]; b.click(); r.push(document.getElementById('home-search').hidden); return r})()")
        check('찾기 ✕: 글자 있으면 지우기, 비어 있으면 달력으로', xs == [True, True, True], xs)
        await ev("closeSearch()")
        # 회차마다 설명 한 군데만 다른 같은 이벤트(하트비트 책갈피) — 공통 설명은 한 번, 다른 부분은 회차 줄에
        sp = await ev("""(()=>{const mk=(t,x)=>({name:'책갈피',startDate:'2026-11-16',endDate:'2026-11-16',times:[t],description:`유료 1매당 1개, 이 회차 책갈피: ${x} (총 3종), 매표소에서 수령`});
          const r=evSplitDesc([mk('20:00','공범이 된 목격자'),mk('16:00','심폐소생일지')]);return r&&[r.head,r.mid(mk('','고자질하는 심장').description)]})()""")
        check('이벤트: 회차마다 다른 설명은 공통 한 번 + 회차 줄에 다른 부분', sp == ['유료 1매당 1개, 이 회차 책갈피: 회차마다 다름(아래) (총 3종), 매표소에서 수령', '고자질하는 심장'], sp)
        # 공연 정보 비교: 이름이 같은 배역 칸(게스트 여러 칸)은 묶어서 — 한 명 빠지면 그 한 명만
        cd = await ev("""(async()=>{await ensureCatalog();const w=catalog('all').works.find(x=>/정찬콘/.test(x.name)); if(!w) return 'no-work'; const ks=((infoOf(w)||{}).roles||[]).map(r=>r.key).slice(0,4);
          const mk=a=>ks.slice(0,a.length).map((k,i)=>k+'='+a[i]).join('|'), K='2026-12-31 20:00';
          return diffSnapshots({[w.id]:{sess:{[K]:mk(['가','나','다','라'])},ev:{}}},{[w.id]:{sess:{[K]:mk(['나','다','라'])},ev:{}}}).works.map(x=>x.cast.map(c=>c.t))})()""")
        check('공연 정보 비교: 같은 배역 칸은 묶어서 (게스트 한 명 빠짐)', cd == [['게스트 빠짐 가']], cd)
        # 탭 순서 — ▲▼ 로 바꾸고, 탭 없는 작품(배우 ♡로만 들어온 것)은 제자리
        to = await ev("""(()=>{const keep=localStorage.getItem(APPS_KEY);const mk=(id,v)=>({id,name:id,icon:'',color:'#888',scheduleUrl:'x'+id,appUrl:'',kind:'data',recordsKey:'k'+id,...(v?{viaActor:true}:{})});
          saveApps([mk('a'),mk('b'),mk('v',1),mk('c')]);moveTab('c',-1);const r1=getApps().map(a=>a.id).join('');
          applyTabOrder(['b','c','a']);const r2=getApps().map(a=>a.id).join('');localStorage.setItem(APPS_KEY,keep);return [r1,r2]})()""")
        check('탭 순서: 끌기로 바꾸고 탭 없는 작품은 제자리', to == ['acvb', 'bcva'], to)
        # 첫공·막공 — 이름 뒤 작은 '첫공'/'막공' (11/29부터 굵게 대신), 해당 배우만, 전원이면 전원(개막·전체 막공)
        fl = await ev("""(async()=>{await ensureCatalog();const mk=(d,t,a,b)=>({date:d,time:t,r1:a,r2:b});
          const rows=[mk('2026-12-01','20:00','가','나'),mk('2026-12-02','20:00','다','나'),mk('2026-12-03','20:00','가','다'),mk('2026-12-04','20:00','가','나')];
          const w={id:'show_fltest',kind:'data'}; schedules[w.id]=rows; dataInfo[w.id]={endDate:'2026-12-04',roles:[{key:'r1'},{key:'r2'}]};
          const out=rows.map(r=>castHtml(w,r)); delete schedules[w.id]; delete dataInfo[w.id]; return out})()""")
        F = lambda n, t: n + '&nbsp;<span class="fl-tag">' + t + '</span>'
        check('첫공·막공 배우는 이름 뒤 작은 글자 (전원이면 전원)', fl == [F('가','첫공') + ' · ' + F('나','첫공'), F('다','첫공') + ' · 나', '가 · ' + F('다','막공'), F('가','막공') + ' · ' + F('나','막공')], fl)
        # 공지로 먼저 알려진 막공(lastShows) — 스케줄이 끝까지 안 열려도 그 회차에서 표시
        ls = await ev("""(async()=>{const mk=(d,t,a,b)=>({date:d,time:t,r1:a,r2:b});
          const rows=[mk('2026-12-01','20:00','가','나'),mk('2026-12-02','20:00','다','나'),mk('2026-12-03','20:00','가','다')];
          const w={id:'show_lstest',kind:'data'}; schedules[w.id]=rows; dataInfo[w.id]={endDate:'2026-12-31',lastShows:{'나':'2026-12-02 20:00'}};
          const out=rows.map(r=>castHtml(w,r)); delete schedules[w.id]; delete dataInfo[w.id]; return out})()""")
        check('공지된 막공(lastShows)은 스케줄이 덜 열려도 표시', ls == [F('가','첫공') + ' · ' + F('나','첫공'), F('다','첫공') + ' · ' + F('나','막공'), '가 · 다'], ls)
        # 관심함: 끝난 작품은 '종료된 작품 n개'로 접고, 누르면 펼친다
        hp = await ev("""(()=>{const keep=localStorage.getItem(APPS_KEY), kh=localStorage.getItem(HEARTS_KEY);
          const mk=(id,d)=>({id,name:id,icon:'',color:'#888',scheduleUrl:'x'+id,appUrl:'',kind:'data',recordsKey:'k'+id});
          saveApps([mk('show_live'),mk('show_done')]); schedules.show_live=[{date:'2099-01-01',time:'20:00'}]; schedules.show_done=[{date:'2000-01-01',time:'20:00'}];
          saveHearts({works:['show_done','show_live'],actors:[]}); _hpEndedOpen=false; document.getElementById('home-hearts').hidden=false; renderHearts();
          const t1=document.getElementById('hearts-body').innerText; _hpEndedOpen=true; renderHearts(); const t2=document.getElementById('hearts-body').innerText;
          _hpEndedOpen=false; document.getElementById('home-hearts').hidden=true; localStorage.setItem(APPS_KEY,keep||'[]'); if(kh) localStorage.setItem(HEARTS_KEY,kh); _hearts=null;
          return [t1.includes('show_live') && !t1.includes('show_done') && t1.includes('종료된 작품 1개'), t2.includes('show_done')]})()""")
        check('관심함: 끝난 작품은 접어 두고 펼치기', hp == [True, True], hp)
        # 달력 시작 요일 (요청 폼 11/12) — 2026-11-01 은 일요일
        dq = "()=>{currentYear=2026;currentMonth=10;setCalView('month');renderCalendar();return [[...document.querySelectorAll('#cal-dow .dow-cell')].map(e=>e.textContent).join(''),[...document.querySelector('#cal-days').children].findIndex(c=>c.textContent.trim().startsWith('1'))]}"
        mon = await ev(dq); await ev("setWeekStart('month','sun')"); sun = await ev(dq)
        wk = await ev("()=>{setCalView('week');weekStart=null;renderCalendar();const a=weekStart.getDay();setWeekStart('week','sun');const b=weekStart.getDay();setCalView('month');return [a,b]}")
        check('달력 시작 요일: 월간·주간 따로, 기본 월요일', mon == ['월화수목금토일', 6] and sun == ['일월화수목금토', 0] and wk == [1, 0], [mon, sun, wk])
        await ev("setWeekStart('month','mon');setWeekStart('week','mon')")
        # 달력 모양 (11/29) — 색 글씨(기본) / 색 바탕. 기기에 저장, 백업에 포함
        has_chip = "typeof setChipStyle==='function' && !!document.getElementById('set-chip')"
        await ev("""()=>{const t=new Date();currentYear=t.getFullYear();currentMonth=t.getMonth();setCalView('month');setCalMode('all');
          saveCustom([...getCustom().filter(e=>e.id!=='chipT'),{id:'chipT',kind:'show',date:todayStr,time:'19:30',name:'칩검사',color:'#12161F',photoIds:[]}]);renderCalendar();openSettings()}""")
        await pg.wait_for_timeout(300)
        got = await ev(f"""()=>{{const c=[...document.querySelectorAll('#cal-grid .sess-card')].find(x=>x.textContent.includes('칩검사'));
          if(!c||!({has_chip})) return ['준비 안 됨', !!c];
          const n=getComputedStyle(c.querySelector('.sess-card-name')), bg3=getComputedStyle(document.body).getPropertyValue('--bg3').trim();
          const probe=document.createElement('i');probe.style.color=bg3;document.body.appendChild(probe);const bg3c=getComputedStyle(probe).color;probe.remove();
          return [localStorage.getItem(HUB_NS+'chip_style'), document.getElementById('cal-grid').classList.contains('chip-fill'),
            document.querySelector('#set-chip .chip-pv.on')?.dataset.v, n.opacity, getComputedStyle(c).backgroundColor===bg3c]}}""")
        check('달력 모양: 기본은 색 글씨(회색 칩·이름 불투명)', got == [None, False, 'text', '1', True], got)
        if await ev(has_chip):
            await pg.click('#set-chip .chip-pv[data-v="fill"]'); await pg.wait_for_timeout(200)
            a = await ev("[localStorage.getItem(HUB_NS+'chip_style'), document.getElementById('cal-grid').classList.contains('chip-fill'), document.querySelector('#set-chip .chip-pv.on')?.dataset.v]")
            await pg.reload(); await settle(pg, 2500); await ev("openSettings()"); await pg.wait_for_timeout(300)
            r = await ev("[document.getElementById('cal-grid').classList.contains('chip-fill'), document.querySelector('#set-chip .chip-pv.on')?.dataset.v]")
            check('달력 모양: 고르면 저장되고 다시 열어도 유지', a == ['fill', True, 'fill'] and r == [True, 'fill'], [a, r])
        else:
            check('달력 모양: 고르면 저장되고 다시 열어도 유지', False, '설정 없음')
        # 다크에서 FATED 류 아주 어두운 색(#12161F) 시각이 칩 바탕 위에서 읽혀야 한다 (명암비 4.5 이상)
        got = await ev("""()=>{try{setChipStyle('text');}catch(e){}setTheme('dark');const t=new Date();currentYear=t.getFullYear();currentMonth=t.getMonth();setCalView('month');renderCalendar();
          const c=[...document.querySelectorAll('#cal-grid .sess-card')].find(x=>x.textContent.includes('칩검사'));if(!c) return null;
          const cv=document.createElement('canvas');cv.width=cv.height=1;const x=cv.getContext('2d',{willReadFrequently:true});
          const px=(...cols)=>{x.clearRect(0,0,1,1);cols.forEach(s=>{x.fillStyle='#000';x.fillStyle=s;x.fillRect(0,0,1,1)});return [...x.getImageData(0,0,1,1).data].slice(0,3)};
          const lum=([r,g,b])=>[r,g,b].map(v=>{v/=255;return v<=0.03928?v/12.92:Math.pow((v+0.055)/1.055,2.4)}).reduce((a,v,i)=>a+v*[0.2126,0.7152,0.0722][i],0);
          const page=getComputedStyle(document.body).backgroundColor, bg=getComputedStyle(c).backgroundColor, fg=getComputedStyle(c.querySelector('.sess-card-time')).color;
          const L1=lum(px(page,bg,fg)), L2=lum(px(page,bg));return Math.round((Math.max(L1,L2)+0.05)/(Math.min(L1,L2)+0.05)*100)/100}""")
        check('달력 모양: 다크 색 글씨, 아주 어두운 작품색(#12161F)도 시각이 바탕보다 충분히 밝음', got is not None and got >= 4.5, got)
        # 백업에 들어가고 복원(덮어쓰기)하면 돌아온다 — HUB_NS 키라 다른 화면 설정(통계 버튼 등)과 같이
        if await ev(has_chip):
            await ev("""()=>{setChipStyle('fill');const hub={};backupKeys().forEach(k=>{if(k.startsWith(HUB_NS)) hub[k.slice(HUB_NS.length)]=localStorage.getItem(k)});
              const apps={};backupKeys().filter(k=>!k.startsWith(HUB_NS)).forEach(k=>apps[k]=localStorage.getItem(k));
              window._bk=hub.chip_style;setChipStyle('text');_restoreData={app:'mu:di',format:1,hub,apps};applyRestore('overwrite')}""")
            await pg.wait_for_timeout(3000)
            got = await ev("[localStorage.getItem(HUB_NS+'chip_style'), document.getElementById('cal-grid').classList.contains('chip-fill')]")
            check('달력 모양: 백업·복원에 들어감', got == ['fill', True], got)
        else:
            check('달력 모양: 백업·복원에 들어감', False, '설정 없음')
        await ev("()=>{try{setChipStyle('text')}catch(e){};saveCustom(getCustom().filter(e=>e.id!=='chipT'));closeSettings();renderCalendar()}")
        check('페이지 오류 없음 (1)', not errs, '; '.join(errs)[:200])
        await pg.context.close()


# ── 구역: 기타·옮기기·복사·붙여넣기 (둘째 페이지) ──
async def extra(b):
    if True:
        pg2, errs2 = await page(b)
        e2 = pg2.evaluate
        for recs, want, label in (([], ['none', False], '기타 정리: 기록 없으면 뺌'),
                                   ([{'date': '2026-12-31', 'time': '20:00', 'showId': 'x'}], [True, False], '기타 정리: 기록 있으면 ♥ 없이 예매 회차만')):
            await e2("""r=>{localStorage.removeItem(HUB_NS+'extra_tidied');addExtraApp();saveExtraRecords(r);}""", recs)
            await pg2.reload(); await settle(pg2, 2500)
            got = await e2("[getApps().find(a=>a.id===EXTRA_ID)?.viaActor ?? 'none', getHearts().works.includes(EXTRA_ID)]")
            check(label, got == want, got)
            await e2("saveExtraRecords([]);saveApps(getApps().filter(a=>a.id!==EXTRA_ID))")
        await e2("""()=>{localStorage.setItem(HUB_NS+'extra_tidied','1');const a=getApps();a.push({...EXTRA_APP,viaActor:true});saveApps(a);
          saveExtraRecords([{date:'2026-12-18',time:'20:00',show:'H.WINTER',showId:'hwinter2026',seat:'B열 3번'}]);
          const n=getNotes();n[noteKeyFor(EXTRA_ID,'2026-12-18',{time:'20:00',_showId:'hwinter2026'})]={memo:'메모',photoIds:[]};saveNotes(n);}""")
        await pg2.reload(); await settle(pg2, 6000)
        got = await e2("""({extra:extraRecords().length, show:extraRecords(recKeyOf('show_hwinter2026')).map(r=>r.seat),
           note:(getNotes()[noteKeyFor('show_hwinter2026','2026-12-18',{time:'20:00'})]||{}).memo, hasExtra:getApps().some(a=>a.id===EXTRA_ID)})""")
        check('기타 → 작품으로 옮긴 공연(H.WINTER): 예매·좌석·메모가 따라옴', got == {'extra': 0, 'show': ['B열 3번'], 'note': '메모', 'hasExtra': False}, got)
        # 정보만 → 전용 앱으로 바뀐 작품(리플리): 예전 항목을 빼고 ♥·필터를 앱으로. 허브 예매 기록이 있으면 그대로 둔다
        old = "({id:'show_ripley2026',kind:'data',name:'리플리',icon:'✒️',color:'#8A5A5A',scheduleUrl:location.origin+'/otk-test/shows/ripley2026.json',appUrl:'',deepLink:false,recordsKey:HUB_NS+'rec_ripley2026'})"
        for recs, label in (([], '정보만 → 앱: 예전 항목 빼고 ♥·필터를 앱으로'), ([{'date': '2026-12-23', 'time': '20:00'}], '정보만 → 앱: 허브 예매 기록이 있으면 그대로 둠')):
            await e2("localStorage.clear()")
            await e2(f"""r=>{{localStorage.setItem(APPS_KEY,JSON.stringify([{old}]));saveHearts({{...getHearts(),works:['show_ripley2026']}});
              saveFilter({{v:3,offWorks:['show_ripley2026'],offActors:[],off:[]}});saveExtraRecords(r,HUB_NS+'rec_ripley2026');}}""", recs)
            await pg2.reload(); await settle(pg2, 7000)
            got = await e2("[getApps().map(a=>a.id).sort(), getHearts().works, getFilter().offWorks]")
            want = [['app_ripley2026'], ['app_ripley2026'], ['app_ripley2026']] if not recs else [['show_ripley2026'], ['show_ripley2026'], ['show_ripley2026']]
            check(label, got == want, got)
        # ♥ 이전 방식(탭만 있고 ♥ 비어 있음)으로 복원된 기기 — 탭 작품을 ♥ 로 옮긴다
        await e2("localStorage.clear()")
        await e2("""()=>{const mk=(id)=>({id,name:id,icon:'',color:'#888',scheduleUrl:'x'+id,appUrl:'',kind:'data',recordsKey:'k'+id});
          localStorage.setItem(APPS_KEY,JSON.stringify([mk('show_a'),{...mk('show_b'),viaActor:true}]));localStorage.setItem(HEARTS_KEY,JSON.stringify({works:[],actors:[]}));_hearts=null}""")
        check('♥ 비고 탭만 있는 옛 데이터 → 탭 작품을 ♥ 로', await e2("getHearts().works.join()") == 'show_a')
        # ♥ 없이 예매 기록만 있어도 '아직 달력에 넣은 공연이 없어요' 안내는 숨긴다 (♥ 이전 백업 복원, 11/14)
        await e2("localStorage.clear()")
        await e2("localStorage.setItem('ikkisup_records', JSON.stringify([{id:'x',date:'2026-12-01',time:'20:00',isBooked:true}]))")
        await pg2.reload(); await settle(pg2, 8000)
        check('♥ 없이 기록만 있어도 빈 안내 숨김', await e2("getHearts().works.length===0 && document.getElementById('hub-empty').hidden"))
        # 전용 페이지에만 예매 기록이 있고 허브에 안 넣은 작품 → ♥ 없이 '예매만'으로 들어와 달력에 (요청 폼 11/13 FATED)
        await e2("localStorage.clear()")
        await e2("localStorage.setItem('fated_records', JSON.stringify([{id:'x1',date:'2026-12-01',time:'20:00',isBooked:true}]))")
        await pg2.reload(); await settle(pg2, 8000)
        got = await e2("[getApps().map(a=>[a.id,!!a.viaActor]), getHearts().works, (getAttended()['2026-12-01']||[]).length]")
        check('예매 기록만 있는 전용 페이지 작품도 달력에 (♥ 없이)', got == [[['app_fated', True]], [], 1], got)
        # 정보만 작품이 전용 페이지로 바뀔 때 — 사진·메모만 남긴 회차가 있으면 예전 항목을 지우지 않는다 (리뷰 11/15)
        rip = "localStorage.setItem(HUB_NS+'apps', JSON.stringify([{id:'show_ripley2026',name:'리플리',icon:'🎭',color:'#888',kind:'data',scheduleUrl:SITE+'/shows/ripley2026.json',appUrl:'',recordsKey:HUB_NS+'rec_ripley2026'}]))"
        await e2("localStorage.clear()"); await e2(rip)
        await pg2.reload(); await settle(pg2, 8000)
        dropped = await e2("!getApps().some(a=>a.id==='show_ripley2026')")
        await e2("localStorage.clear()"); await e2(rip)
        await e2("localStorage.setItem(HUB_NS+'notes', JSON.stringify({'show_ripley2026__2026-12-23__19:30':{memo:'사진만',photoIds:[]}}))")
        await pg2.reload(); await settle(pg2, 8000)
        kept = await e2("getApps().some(a=>a.id==='show_ripley2026')")
        check('정보만→전용 페이지: 메모만 있는 작품은 남김 (메모 없으면 옮김)', dropped and kept, [dropped, kept])
        # 정보만 작품 예매 기록 → 양도글 복사 (11/17): 제목·날짜·캐스트·좌석 범위, 가격 없음, 지난 회차엔 버튼 없음
        hat = "localStorage.setItem(HUB_NS+'apps', JSON.stringify([{id:'show_hatshepsut2026',name:'하트셉수트',icon:'🌙',color:'#888',kind:'data',scheduleUrl:SITE+'/shows/hatshepsut2026.json',appUrl:'',recordsKey:HUB_NS+'rec_hatshepsut2026'}]))"
        await e2("localStorage.clear()"); await e2(hat)
        await e2("localStorage.setItem(HUB_NS+'rec_hatshepsut2026', JSON.stringify([{id:'h1',date:'2026-12-26',time:'19:00',show:'하트셉수트',seatZone:'B',seatNumber:1,price:77000,status:''}]))")
        await pg2.reload(); await settle(pg2, 8000)
        import re
        # 회차 자세히 창(내 기록 보기 옆)에도 버튼 — 사용자가 여기서 찾음(11/17). 11/29부터 이름 '정보 복사'(이모지 없음),
        # 날짜 상세 표 줄과 같은 규칙: 앞으로의 예매·미정만 (지난 회차·기록 없음·양도만 있으면 없음). 옛 selling 기록은 미정(12/5)
        got = await e2("""(()=>{const has=()=>[...document.querySelectorAll('#ev-sheet-body .ev-btn')].map(b=>b.textContent.trim()).filter(t=>t.includes('복사'));
          const K=HUB_NS+'rec_hatshepsut2026',keep=localStorage.getItem(K),put=rs=>localStorage.setItem(K,JSON.stringify(rs));
          const base={date:'2026-12-26',time:'19:00',show:'하트셉수트',seatZone:'B',seatNumber:1,status:''};
          todayStr='2026-12-01';openEvSess('show_hatshepsut2026','2026-12-26','19:00','',0);const a=has();
          todayStr='2027-01-01';openEvSess('show_hatshepsut2026','2026-12-26','19:00','',0);const b=has();
          todayStr='2026-12-01';openEvSess('show_hatshepsut2026','2026-12-27','14:00','',0);const c=has();
          put([{...base,id:'t1',tentative:true}]);openEvSess('show_hatshepsut2026','2026-12-26','19:00','',0);const d=has();
          put([{...base,id:'t2',selling:true,salePrice:70000}]);openEvSess('show_hatshepsut2026','2026-12-26','19:00','',0);const e=has();
          put([{...base,id:'t3',status:'양도',transferTo:'친구'}]);openEvSess('show_hatshepsut2026','2026-12-26','19:00','',0);const f=has();
          localStorage.setItem(K,keep);closeEvSheet();return [a,b,c,d,e,f]})()""")
        check('회차 자세히 창 정보 복사 버튼 (예매·미정(옛 양도 예정 포함)만, 지난·양도 없음)', got == [['정보 복사'], [], [], ['정보 복사'], ['정보 복사'], []], got)
        # 월별 통계 (11/27): 앱 기록 + 내 일정 공연 출연 칸이 같은 배우로 합쳐 세짐, 양도·미정은 빼고, 동명이인 안 고르면 (?)
        got = await e2("""(()=>{const row=(schedules['show_hatshepsut2026']||[]).find(s=>s.date==='2026-12-26'&&s.time==='19:00');
          const actor=bareName(getActorFields(row).map(k=>row[k])[0]);
          localStorage.setItem(CUSTOM_KEY, JSON.stringify([
            {id:'s1',kind:'show',name:'가상 연극',date:'2026-12-05',time:'15:00',cast:actor+'(역), 김도현'},
            {id:'s2',kind:'show',name:'가상 연극',date:'2026-12-06',time:'15:00',cast:actor,tentative:true},
            {id:'s3',kind:'show',name:'가상 연극',date:'2026-12-07',time:'15:00',cast:'김도현',castIds:{'김도현':'2'}}]));
          todayStr='2026-12-10';_stMonth='2026-12';openStats();
          const t=document.getElementById('st-body').innerText;
          const chips=[...document.querySelectorAll('.st-actors span')].map(x=>x.textContent);
          return [t.includes('2회 관람')&&t.includes('예정 1회')&&t.includes('미정 1'), chips.some(c=>c.startsWith(actor)&&c.endsWith('2')),
            chips.some(c=>c==='김도현(?)1'), chips.some(c=>c.startsWith('김도현 ·')&&c.endsWith('1'))]})()""")
        await e2("localStorage.removeItem(CUSTOM_KEY);document.getElementById('ov-stats').classList.remove('open')")
        check('월별 통계: 관람·예정·미정, 출연 칸 배우가 회차 캐스팅과 합쳐짐, 동명이인', got == [True, True, True, True], got)
        got = await e2("""(()=>{const b=document.getElementById('stats-btn'), vis=()=>b.offsetParent!==null;
          const a0=vis(); openSettings(); applyStatsBtn(); document.getElementById('stats-row').click(); const a1=vis();
          document.getElementById('stats-row').click(); const a2=vis(); closeSettings(); return [a0,a1,a2]})()""")
        check('📊 버튼: 기본 보임(12/7), 설정에서 숨기기·보이기', got == [True, False, True], got)
        # 보기 필터 (11/28): 한 줄 + 스위치, 종료된 작품은 접힘, 배우 줄 작품 이름 → 그 작품에서만 빼기(취소선), 모두 켜기는 제목 줄
        got = await e2("""(()=>{const keepH=localStorage.getItem(HEARTS_KEY), keepF=localStorage.getItem(FILTER_KEY);
          const a=getApps()[0]; if(!a) return 'no-app';
          const n=(()=>{for(const s of (schedules[a.id]||[]).filter(s=>s.date>=todayStr)){const k=getActorFields(s).find(k=>typeof s[k]==='string');if(k)return s[k]}})();
          saveHearts({...getHearts(),works:[a.id],actors:[n]}); saveFilter({v:3,offWorks:[],offActors:[],off:[]});
          openFilter(); const q=s=>document.querySelector(s);
          const r0=[!q('#fx-allon'), q('.fx-li[role=switch]').getAttribute('aria-checked')];
          q('.fx-li[role=switch]').click(); const r1=[getFilter().offWorks.includes(a.id), !q('#fx-allon'), q('.fx-li[role=switch]').classList.contains('off')];
          const w=q('.fx-w'); w.click(); const r2=[getFilter().off.length, q('.fx-w').getAttribute('aria-checked')==='false'];
          q('#fx-allon').click(); const r3=[filterActive(), !q('#fx-allon')];
          closeFilter(); if(keepH) localStorage.setItem(HEARTS_KEY,keepH); else localStorage.removeItem(HEARTS_KEY); _hearts=null;
          if(keepF) localStorage.setItem(FILTER_KEY,keepF); else localStorage.removeItem(FILTER_KEY);
          return [r0,r1,r2,r3]})()""")
        check('보기 필터: 스위치·작품별 빼기·모두 켜기', got == [[True,'true'],[True,False,True],[1,True],[False,True]], got)
        # 보기 필터 접기 (11/28): 꺼 둔 것은 안 접힘, 배우 칩 진행 중 3개 + +N(펼치면 지난 작품까지), 공연 없는 배우 접기, 보는 달에 공연 있던 작품은 앞에
        got = await e2("""(()=>{const keepH=localStorage.getItem(HEARTS_KEY), keepF=localStorage.getItem(FILTER_KEY), keepT=todayStr, keepY=currentYear, keepM=currentMonth, keepV=localStorage.getItem(CAL_VIEW_KEY);
          const R=getApps()[0]; if(!R) return 'no-app'; const A=[0,1,2,3,4,5,6].map(i=>i===5?R:{id:'fxfake'+i,name:'가짜'+i,icon:''}); const keepS=A.map(a=>schedules[a.id]);
          const row=(d,x)=>({date:d,time:'19:30',role1:x});
          A.forEach((a,i)=>schedules[a.id]= i<5 ? [row('2026-12-1'+(i+1),'가상배우')] : i===5 ? [row('2026-08-05','가상배우')] : [row('2026-09-01','가상배우'),{date:'2026-09-02',time:'19:30',role1:'가상둘'}]);
          const keepI=actorIndex; actorIndex=()=>new Map([['가상배우',A],['가상둘',[A[6]]]]);
          const keepF2=getActorFields; getActorFields=s=>Object.keys(s).filter(k=>k.startsWith('role'));
          todayStr='2026-12-10'; localStorage.setItem(CAL_VIEW_KEY,'month'); currentYear=2026; currentMonth=11;
          saveHearts({...getHearts(),works:[A[5].id],actors:['가상배우','가상둘']}); saveFilter({v:3,offWorks:[],offActors:[],off:[]});
          _fxIdleOpen=false; _fxDoneOpen=false; _fxOpenActors.clear(); openFilter();
          const q=s=>document.querySelector(s), chips=()=>[...document.querySelectorAll('.fx-w')].map(b=>b.textContent.trim()), more=()=>q('.fx-more')?.textContent;
          const r=[];
          r.push([chips().length, more(), !!q('#fx-idle'), !!q('#fx-wdone')]);                 // 3개 +4, 가상둘 접힘, 종료 작품 접힘
          q('.fx-more').click(); r.push([chips().length, more(), chips().filter(c=>c.endsWith('종료')).length]);   // 7개(지난 2개), 접기
          q('.fx-more').click(); saveFilter({v:3,offWorks:[A[5].id],offActors:[],off:[offKey(A[6].id,'가상배우'),offKey(A[6].id,'가상둘')]}); renderActorFilters();
          r.push([chips().length, more(), !!q('#fx-idle'), !!q('#fx-wdone')]);                 // 가상배우: 꺼 둔 지난 작품 + 3개, 가상둘은 꺼 둔 칩 때문에 밖으로, 꺼 둔 종료 작품은 접힘(12/7)
          schedules[A[5].id]=[row('2026-12-03','가상배우')]; saveFilter({v:3,offWorks:[],offActors:[],off:[]}); renderActorFilters();
          r.push([!chips()[0].includes(A[5].name), !!q('#fx-wdone')]);   // 이번 달에 막공한 작품은 진행 중보다 앞에 안 섬, 관심 작품에서도 접힘
          schedules[A[5].id]=[row('2026-08-05','가상배우')]; currentMonth=7; renderActorFilters();
          r.push([chips()[0].startsWith(A[5].icon?A[5].icon+' '+A[5].name:A[5].name), !!q('#fx-wdone')]);   // 8월 보면 8월 작품이 맨 앞, 접히지 않음
          closeFilter(); A.forEach((a,i)=>{ if(keepS[i]===undefined) delete schedules[a.id]; else schedules[a.id]=keepS[i]; }); actorIndex=keepI; getActorFields=keepF2; todayStr=keepT; currentYear=keepY; currentMonth=keepM;
          if(keepV) localStorage.setItem(CAL_VIEW_KEY,keepV); else localStorage.removeItem(CAL_VIEW_KEY);
          if(keepH) localStorage.setItem(HEARTS_KEY,keepH); else localStorage.removeItem(HEARTS_KEY); _hearts=null;
          if(keepF) localStorage.setItem(FILTER_KEY,keepF); else localStorage.removeItem(FILTER_KEY); renderCalendar();
          return r})()""")
        check('보기 필터 접기: 꺼 둔 배우 안 접힘·꺼 둔 종료 작품은 접힘·+N·공연 없는 배우·보는 달 우선', got == [[3,'+4',True,True],[7,'접기',2],[5,'+3',False,True],[True,True],[True,False]], got)
        # 보기 필터 접기 (11/29 이준우): 작품 3개 이하(진행 중 2 + 종료 1)도 +1 펼친 뒤 접기가 나와야 함
        got = await e2("""(()=>{window._fx3={H:localStorage.getItem(HEARTS_KEY),F:localStorage.getItem(FILTER_KEY),T:todayStr,Y:currentYear,M:currentMonth,V:localStorage.getItem(CAL_VIEW_KEY),I:actorIndex,AF:getActorFields};
          const A=[0,1,2].map(i=>({id:'fx3fake'+i,name:'가짜'+i,icon:''})); _fx3.A=A; _fx3.S=A.map(a=>schedules[a.id]);
          const row=d=>({date:d,time:'19:30',role1:'가상셋'});
          schedules[A[0].id]=[row('2026-12-11')]; schedules[A[1].id]=[row('2026-12-12')]; schedules[A[2].id]=[row('2026-09-01')];
          actorIndex=()=>new Map([['가상셋',A]]); getActorFields=s=>Object.keys(s).filter(k=>k.startsWith('role'));
          todayStr='2026-12-10'; localStorage.setItem(CAL_VIEW_KEY,'month'); currentYear=2026; currentMonth=11;
          saveHearts({...getHearts(),works:[],actors:['가상셋']}); saveFilter({v:3,offWorks:[],offActors:[],off:[]});
          _fxIdleOpen=false; _fxDoneOpen=false; _fxOpenActors.clear(); openFilter();
          const q=s=>document.querySelector(s), chips=()=>document.querySelectorAll('.fx-w').length, more=()=>q('.fx-more')?.textContent;
          const r=[[chips(), more()]]; q('.fx-more')?.click(); r.push([chips(), more()]); return r})()""")
        await pg2.screenshot(path=os.path.join(OUT, 'fx_fold3_open.png'), animations='disabled')
        got += await e2("""(()=>{const q=s=>document.querySelector(s), r=[];
          q('.fx-more')?.click(); r.push([document.querySelectorAll('.fx-w').length, q('.fx-more')?.textContent]);
          const k=_fx3; closeFilter(); k.A.forEach((a,i)=>{ if(k.S[i]===undefined) delete schedules[a.id]; else schedules[a.id]=k.S[i]; }); actorIndex=k.I; getActorFields=k.AF; todayStr=k.T; currentYear=k.Y; currentMonth=k.M;
          if(k.V) localStorage.setItem(CAL_VIEW_KEY,k.V); else localStorage.removeItem(CAL_VIEW_KEY);
          if(k.H) localStorage.setItem(HEARTS_KEY,k.H); else localStorage.removeItem(HEARTS_KEY); _hearts=null;
          if(k.F) localStorage.setItem(FILTER_KEY,k.F); else localStorage.removeItem(FILTER_KEY); _fxOpenActors.clear(); delete window._fx3; renderCalendar();
          return r})()""")
        check('보기 필터 접기: 작품 3개 이하 배우도 펼치면 접기 (진행 중 2 + 종료 1)', got == [[2,'+1'],[3,'접기'],[2,'+1']], got)
        # 작품 탭 줄 (11/28): 없으면 줄·칸막이 없음, 들어가면 한 줄, 넘치면 아이콘 아래 둘째 줄
        got = await e2("""(()=>{const keep=localStorage.getItem(APPS_KEY), kv=localStorage.getItem(HIDDEN_KEY);
          const mk=i=>({id:'show_fk'+i,name:'가짜'+i,icon:'',color:'#888',scheduleUrl:'xfk'+i,appUrl:'',kind:'data',recordsKey:'kfk'+i});
          const hd=document.querySelector('.header'), sep=document.querySelector('.hd-sep'), tabs=document.getElementById('app-tabs'), heart=document.querySelector('.hbtn-heart');
          const st=()=>[hd.classList.contains('tabs-wrap'), sep.offsetParent!==null, tabs.children.length?tabs.getBoundingClientRect().top>=heart.getBoundingClientRect().bottom:null, document.documentElement.scrollWidth<=innerWidth];
          localStorage.removeItem(HIDDEN_KEY);
          saveApps([]);renderTabs();const a=st();
          saveApps([0,1].map(mk));renderTabs();const b=st();
          saveApps([0,1,2,3,4,5,6,7].map(mk));renderTabs();const c=st();
          if(keep) localStorage.setItem(APPS_KEY,keep); else localStorage.removeItem(APPS_KEY);
          if(kv) localStorage.setItem(HIDDEN_KEY,kv);
          renderTabs();highlightTab(currentView);return [a,b,c]})()""")
        check('작품 탭 줄: 0개 줄 없음 · 2개 한 줄 · 8개 둘째 줄', got == [[False, False, None, True], [False, True, False, True], [True, False, True, True]], got)
        got = await e2("""(()=>{_stMonth='2026-11';openStats();const el=document.getElementById('st-body');
          const tc=(type,x)=>{const tt=new Touch({identifier:1,target:el,clientX:x,clientY:300});el.dispatchEvent(new TouchEvent(type,{touches:type==='touchstart'?[tt]:[],changedTouches:[tt],bubbles:true}))};
          tc('touchstart',300);tc('touchend',150);const a=_stMonth;tc('touchstart',100);tc('touchend',260);tc('touchstart',100);tc('touchend',260);
          const b=_stMonth;document.getElementById('ov-stats').classList.remove('open');return [a,b]})()""")
        check('통계 가로로 밀어 달 넘기기', got == ['2026-12', '2026-10'], got)
        # 내 일정 공연도 아이콘 고르기 (11/27): 공연 목록 따로, 저장, 통계·카드에 반영, 예전 공연 이름 고르면 그 아이콘
        got = await e2("""(async()=>{openCustomForm('2026-12-03');await new Promise(r=>setTimeout(r,300));
          const vis=document.getElementById('cf-icons').offsetParent!==null, first=document.querySelector('#cf-icons button').textContent;
          document.getElementById('cf-name').value='가상 콘서트';[...document.querySelectorAll('#cf-icons button')].find(b=>b.textContent==='🎤').click();
          await saveCustomEvent();const e=getCustom().find(x=>x.name==='가상 콘서트');
          openCustomForm('2026-12-04');await new Promise(r=>setTimeout(r,300));pickCfName('가상 콘서트');const again=_cfIcon;closeCustomForm();
          setCfKind('etc');const etcFirst=document.querySelector('#cf-icons button').textContent;
          localStorage.removeItem(CUSTOM_KEY);return [vis,first,e&&e.icon,customLabel(e),again,etcFirst]})()""")
        check('내 일정 공연 아이콘 고르기', got == [True,'🎭','🎤','🎤 가상 콘서트','🎤','✈️'], got)
        # 내 일정 공연 → 허브 작품 회차로 옮기기 (11/27): 이름 띄어쓰기 무시, 좌석·금액·메모 가져가고 내 일정은 지움
        got = await e2("""(async()=>{todayStr='2026-12-01';
          localStorage.setItem(CUSTOM_KEY, JSON.stringify([{id:'m1',kind:'show',name:'하트 셉수트',date:'2026-12-27',time:'14:00',seatZone:'D',seatNumber:9,price:55000,comment:'첫 관람',vendor:'NOL'},
            {id:'m2',kind:'show',name:'하트셉수트',date:'2026-12-28',time:'03:00'}]));
          await openDay('2026-12-27');const btn=[...document.querySelectorAll('#sheet-content .cu-move')];
          await openDay('2026-12-28');const none=document.querySelectorAll('#sheet-content .cu-move').length;
          if(btn.length!==1) return ['btn',btn.length];
          await moveCustomToWork('m1','show_hatshepsut2026','14:00','');await new Promise(r=>setTimeout(r,300));
          const rec=JSON.parse(localStorage.getItem(HUB_NS+'rec_hatshepsut2026')).find(r=>r.date==='2026-12-27');
          const note=getNotes()['show_hatshepsut2026__2026-12-27__14:00'];
          const left=getCustom().map(e=>e.id);localStorage.removeItem(CUSTOM_KEY);
          return [none, rec&&[rec.time,rec.seatZone,rec.seatNumber,rec.price,rec.memo], note&&note.memo, left]})()""")
        # 메모는 그 표의 표 메모로 (11/29 — 예전엔 회차 메모 notes)
        check('내 일정 공연 → 작품 회차로 옮기기 (메모는 표 메모)', got == [0, ['14:00','D',9,55000,'첫 관람 · 예매처 NOL'], None, ['m2']], got)
        # 출연 자동완성: 쉼표 뒤 이름만 찾고, 고른 동명이인은 castIds 로
        # 카탈로그(작품 50여 개 + 원격 프리셋)가 다 와야 동명이인 후보가 뜬다 — 5초 고정 대기는 망이 느리면 모자랐다(12/4): 다 받을 때까지(최대 20초) 기다린 뒤 후보가 뜰 때까지
        # 12/6: 가끔 [no-btn] 이던 까닭 — 앞에서 localStorage.clear() 로 발견 목록(DISCOVERED_KEY)이 비어, 발견(discoverApps)이 끝나기 전에
        #   ensureCatalog 가 먼저 끝나면 김도현이 나오는 정보만 작품(합창·까마귀)이 카탈로그에 없었다. 허브는 발견이 끝나면 카탈로그를 이어 받게 고쳤고(apps.js),
        #   검사는 발견 → people.json → 카탈로그를 차례로 다 기다린다(시간 경쟁 없음)
        await e2("openCustomForm('2026-12-01')")
        await e2("Promise.race([discoverApps(true).then(()=>peopleReady).then(()=>ensureCatalog()), new Promise(r=>setTimeout(r,30000))])")
        try:
            await pg2.wait_for_function("""(()=>{const el=document.getElementById('cf-cast');el.value='최호승, 김도';cfCastInput();
              return [...document.querySelectorAll('#cf-cast-sugg button')].some(x=>x.textContent.startsWith('김도현')&&x.querySelector('small'))})""", timeout=10000, polling=300)
        except Exception: pass
        got = await e2("""(()=>{const el=document.getElementById('cf-cast');el.value='최호승, 김도';cfCastInput();
          const btns=[...document.querySelectorAll('#cf-cast-sugg button')];const b=btns.find(x=>x.textContent.startsWith('김도현')&&x.querySelector('small'));
          if(!b) return ['no-btn', allPresets().some(p=>p.id==='show_shootthecrow2026'), !!(_catalogRows['show_shootthecrow2026']||[]).length, Object.keys(PEOPLE).length,
            allActorNames().filter(n=>norm(bareName(n)).includes('김도')), btns.map(x=>x.textContent), document.getElementById('cf-cast-sugg').hidden, document.getElementById('ov-custom').classList.contains('open')];b.click();const v=el.value;const ids=cfCastIdsKept(v);closeCustomForm();return [v, Object.keys(ids.castIds||{})]})()""")
        check('출연 자동완성: 마지막 이름만 바꾸고 동명이인 id 남김', got == ['최호승, 김도현, ', ['김도현']], got)
        # 날짜 상세(메모·예매 수정 줄)에도 — 사용자가 여기서도 찾음(11/17)
        got = await e2("""(async()=>{closeEvSheet();todayStr='2026-12-01';await openDay('2026-12-26');
          const h=document.body.innerHTML;let t='';const o=navigator.clipboard;
          try{Object.defineProperty(navigator,'clipboard',{value:{writeText:x=>{t=x;return Promise.resolve()}},configurable:true});}catch(e){}
          copyEvTransfer('show_hatshepsut2026','2026-12-26','19:00','');await new Promise(r=>setTimeout(r,50));
          return [h.includes('>정보 복사</button>'), t]})()""")
        # 11/29 새 형식: 제목에 '양도' 없음·빈 줄 없음·정확한 자리·마지막 줄 산 값
        check('날짜 상세 정보 복사 (정확한 자리, 산 값)', got[0] and got[1] == '뮤지컬 하트셉수트\n12/26(토) 19:00\n전성민 여은\nB열 1번\n77,000원', got)
        check('예매 기록 창엔 복사 버튼 없음 (11/17)', not await e2("!!document.getElementById('xr-copy')"))
        # 전용 페이지 작품 기록도 허브 창에서 바로 (11/17) — 층·열 그대로, 캐스트는 허브가 받은 스케줄에서
        await e2("localStorage.clear()")
        sd = await e2("fetch(SITE+'/ikkisup2026/schedule.json').then(r=>r.json()).then(j=>{const s=(j.schedule||j).find(x=>x.date>='2026-11-20');return [s.date,s.time]})")
        await e2(f"localStorage.setItem('ikkisup_records', JSON.stringify([{{id:'i1',date:'{sd[0]}',time:'{sd[1]}',isBooked:true,seatFloor:'1층',seatZone:'C',seatNumber:7}}]))")
        await pg2.reload(); await settle(pg2, 8000)
        got = await e2(f"""(async()=>{{todayStr='2026-11-01';await openDay('{sd[0]}');const h=document.body.innerHTML.includes('>정보 복사</button>');
          let t='';try{{Object.defineProperty(navigator,'clipboard',{{value:{{writeText:x=>{{t=x;return Promise.resolve()}}}},configurable:true}});}}catch(e){{}}
          copyEvTransfer('app_ikkisup','{sd[0]}','{sd[1]}','');await new Promise(r=>setTimeout(r,50));return [h,t]}})()""")
        check('전용 페이지 작품도 허브에서 정보 복사', got[0] and got[1].startswith('뮤지컬 이끼숲\n') and got[1].endswith('\n1층 C열 7번') and '\n\n' not in got[1] and len(got[1].split('\n')) >= 4, got)
        # 내 일정 추가 공연명 자동완성 (11/17): 별칭으로 작품이 뜨고, 고르면 회차 칩 → 그 작품 예매 기록으로 저장
        await e2("localStorage.clear()")
        await e2("localStorage.setItem(HUB_NS+'custom', JSON.stringify([{id:1,kind:'show',date:'2026-10-01',time:'19:00',name:'레미제라블',color:'#888',photoIds:[]}]))")
        await pg2.reload(); await settle(pg2, 8000)
        got = await e2("""(async()=>{await openCustomForm('2026-12-26');await ensureCatalog();
          const n=document.getElementById('cf-name');n.value='하셉';cfNameInput();
          const sug=document.getElementById('cf-sugg').innerText;
          n.value='레미';cfNameInput();const mine=document.getElementById('cf-sugg').innerText;
          n.value='하셉';cfNameInput();await pickCfWork('show_hatshepsut2026');
          const chips=[...document.querySelectorAll('#cf-sess .chips button')].map(b=>b.textContent);
          document.getElementById('cf-time').value='19:00';renderCfSess();
          document.getElementById('xr-zone').value='C';document.getElementById('xr-num').value='4';
          await saveCustomEvent();await new Promise(r=>setTimeout(r,300));
          const rec=JSON.parse(localStorage.getItem(HUB_NS+'rec_hatshepsut2026')||'[]');
          return [sug.includes('하트셉수트'), mine.includes('레미제라블'), chips, rec.map(r=>[r.date,r.time,r.seatZone,r.seatNumber]), getCustom().length]})()""")
        check('공연명 자동완성 → 작품 회차 예매로 저장', got[:2] == [True, True] and got[2] == ['15:00', '19:00'] and got[3] == [['2026-12-26', '19:00', 'C', 4]] and got[4] == 1, got)
        # 그날 회차가 없으면 내 일정으로
        got = await e2("""(async()=>{await openCustomForm('2026-12-21');await ensureCatalog();
          const n=document.getElementById('cf-name');n.value='하트셉';cfNameInput();await pickCfWork('show_hatshepsut2026');
          const msg=document.getElementById('cf-sess').innerText;await saveCustomEvent();
          return [msg.includes('회차가 없어요'), getCustom().filter(e=>e.name==='하트셉수트').length]})()""")
        check('회차 없는 날은 내 일정으로', got == [True, 1], got)
        await e2("localStorage.clear()")
        # 안 넣은 전용 페이지 작품의 예매 기록 — 새 창이 아니라 허브 안 임시 탭으로 (11/18)
        await pg2.reload(); await settle(pg2, 1500)
        got = await e2("""(async()=>{await ensureCatalog();let opened=0;window.open=()=>{opened++};
          const p=allPresets().find(x=>x.appUrl&&x.deepLink!==false&&!x.kind&&!getApps().some(a=>a.id===x.id));
          await sessTap(p.id,'2026-12-26','15:00','');await new Promise(r=>setTimeout(r,300));
          const a=getApps().find(x=>x.id===p.id)||{};const f=document.getElementById('frame-'+p.id);
          const r=[opened, a.viaActor===true, getHearts().works.includes(p.id), currentView===p.id, !!document.getElementById('btn-'+p.id), !!f&&f.src.includes('date=2026-12-26')];
          switchView('cal');await new Promise(r=>setTimeout(r,200));
          return [...r, getApps().some(x=>x.id===p.id), !!document.getElementById('btn-'+p.id)]})()""")
        check('안 넣은 전용 페이지 예매 기록 → 허브 안 임시 탭 (기록 없이 나오면 빠짐)', got == [0, True, False, True, True, True, False, False], got)
        # 찾기 자세히의 '전용 페이지 ›' 를 누르면 그 작품 탭으로 (11/18)
        got = await e2("""(async()=>{const p=allPresets().find(x=>x.appUrl&&!x.kind&&!getApps().some(a=>a.id===x.id));
          openSearch();await pickSearch('work',p.id);await new Promise(r=>setTimeout(r,500));
          const b=document.querySelector('.srch-tag.go');if(!b)return ['no btn'];b.click();await new Promise(r=>setTimeout(r,600));
          const f=document.getElementById('frame-'+p.id);
          return [currentView===p.id, !!f&&f.classList.contains('active')&&f.src!=='about:blank', document.getElementById('home-search').hidden, getHearts().works.includes(p.id)]})()""")
        check("찾기 '전용 페이지 ›' → 허브 안 그 작품 탭", got == [True, True, True, False], got)
        # 설정의 실험실 — 가져오기·붙여넣기는 그 안에 접혀 있다 (11/19)
        got = await e2("""(()=>{openSettings();const lab=document.getElementById('set-lab');const a=lab.hidden;toggleLab();
          return [a, lab.hidden, [...lab.querySelectorAll('button')].map(b=>b.textContent.trim())]})()""")
        check('실험실을 펼치면 CSV 가져오기·일정 붙여넣기', got == [True, False, ['다른 앱 기록 가져오기 (CSV)', '일정 붙여넣기 (JSON)']], got)
        # 일정 붙여넣기 (JSON 글) — 읽기 (11/19)
        got = await e2("""(()=>{const P=parsePaste('```json\\n[{“name”:“가상의 공연”,"date":"2026.12.26 오후 3시","seat":"1층 C열 7번","price":"55,000원",},{"이름":"레미","날짜":"2027년 1월 10일","시간":"14:00","출연":["가","나"]},{"name":"날짜없음"},{"date":"2026-12-01"},{"name":"틀린날","date":"2026-02-31"},]\\n```');
          return [P.rows.map(r=>[r['제목'],r._ds,r._time,r['좌석'],r['금액'],r['출연']]), P.errs.length, !!parsePaste('안녕').fail, parsePaste('{"list":[{"title":"x","date":"2026-12-01T19:30:00"}]}').rows.map(r=>r._ds+' '+r._time)]})()""")
        check('붙여넣기 읽기: 둥근 따옴표·끝 쉼표·한글 항목·날짜 모양, 못 읽는 항목은 따로',
              got == [[['가상의 공연', '2026-12-26', '15:00', '1층 C열 7번', '55000', ''], ['레미', '2027-01-10', '14:00', '', '', '가, 나']], 3, True, ['2026-12-01 19:30']], got)
        # 붙여넣기 → 미리보기 → 넣기: 허브 회차는 예매 기록, 없는 공연은 🎭 내 일정, 다시 붙이면 겹치지 않음
        await pg2.reload(); await settle(pg2, 1500)
        txt = '[{"name":"하트셉수트","date":"2026-12-26","time":"19:00","seat":"B열 3번","price":66000,"memo":"붙여넣기"},{"name":"가상의 공연","date":"2026-12-27","time":"14:00","place":"어느 극장"},{"name":"빠짐"}]'
        got = await e2("""async(txt)=>{openSettings();openPaste();document.getElementById('paste-text').value=txt;await readPaste();
          const L=impPlan().list.map(x=>[x.kind,x.state]);const box=document.getElementById('set-import').innerText;const items=[...document.querySelectorAll('#set-import .imp-item')].map(e=>e.innerText.replace(/\\s+/g,' ').trim());
          const cb=document.querySelectorAll('#set-import .imp-item input');cb[1].click();const off=impPlan().list.length&&document.getElementById('set-import').innerText.match(/공연 일정으로[^\\d]*(\\d+)/)[1];document.querySelectorAll('#set-import .imp-item input')[1].click();const _r=location.reload;await applyImport();
          const rec=extraRecords(recKeyOf('show_hatshepsut2026')).map(r=>[r.date,r.time,r.seatZone,r.seatNumber,r.price]);
          const cu=getCustom().filter(c=>c.name==='가상의 공연').map(c=>[c.kind,c.date,c.time,c.place]);
          return [L, box.includes('붙여넣은 일정 2건')&&box.includes('못 읽은 항목 1건'), rec, cu, items, [cb.length, off]]}""", txt)
        check('붙여넣기 → 회차 예매 기록 + 🎭 내 일정 (미리보기에 한 줄씩)', got[:4] == [[['match', 'new'], ['show', 'new']], True, [['2026-12-26', '19:00', 'B', 3, 66000]], [['show', '2026-12-27', '14:00', '어느 극장']]] and len(got[4]) == 2 and '하트셉수트' in got[4][0] and '19:00' in got[4][0] and '예매 기록' in got[4][0] and '가상의 공연' in got[4][1] and '내 일정' in got[4][1] and got[5] == [2, '0'], got)
        await pg2.wait_for_timeout(2500)   # 넣은 뒤 새로 고침
        got = await e2("""async(txt)=>{openSettings();openPaste();document.getElementById('paste-text').value=txt;await readPaste();
          return impPlan().list.map(x=>x.state)}""", txt)
        check('같은 글을 다시 붙여도 새로 넣을 것 없음', got and all(x != 'new' for x in got), got)
        # 링크로 일정 받기 — #add=<JSON> 으로 열면 미리보기만 뜨고(저장 안 함) 주소에서 지운다 (11/19)
        import urllib.parse, base64
        js = '[{"name":"링크로 온 공연","date":"2027-02-01","time":"19:30","place":"어느 극장"}]'
        await e2("localStorage.clear()")
        await pg2.goto('about:blank'); await pg2.goto(BASE + '#add=' + urllib.parse.quote(js)); await settle(pg2, 4000)   # 새로 여는 경우
        got = await e2("""[location.hash, document.getElementById('ov-settings').classList.contains('open'), !!_imp&&_imp.rows.map(r=>r['제목']+' '+r._ds+' '+r._time), getCustom().length]""")
        check('#add= 링크 → 미리보기 (저절로 저장 안 함, 주소에서 지움)', got == ['', True, ['링크로 온 공연 2027-02-01 19:30'], 0], got)
        await e2("location.hash='#add=" + base64.urlsafe_b64encode(js.encode()).decode().rstrip('=') + "'"); await pg2.wait_for_timeout(1500)
        got = await e2("""[location.hash, !!_imp&&_imp.rows.map(r=>r['제목'])]""")
        check('열려 있는 중에 온 링크(base64)도 받음', got == ['', ['링크로 온 공연']], got)
        # 내 일정 공연 카드 — 회차 카드와 같은 모양, 버튼은 [✏️ 수정] 하나·삭제는 수정 창 안 (A안 11/20) · 미정은 점선
        await e2("localStorage.clear()"); await pg2.reload(); await settle(pg2, 2500)
        # 회차를 못 찾은 기록도 날짜 상세에 — 허브가 새 스케줄을 받기 전엔 '일정 없음'만 떴다 (샤이닝 2차, 11/26)
        got = await e2("""async()=>{
          saveApps([{id:'app_t',name:'시험앱',icon:'✨',color:'#555',scheduleUrl:'x',appUrl:'',kind:'data',recordsKey:'k_app_t'}]);
          schedules['app_t']=[{date:'2027-01-05',time:'20:00',a:'갑'}];
          localStorage.setItem('k_app_t', JSON.stringify([{id:1,date:'2027-01-08',time:'20:00',isBooked:false,seatZone:'C',seatNumber:3},{id:2,date:'2027-01-05',time:'20:00'}]));
          await openDay('2027-01-08'); const a=document.getElementById('sheet-content').innerText;
          await openDay('2027-01-05'); const b=document.getElementById('sheet-content').innerText;
          document.getElementById('ov-detail').classList.remove('open'); localStorage.removeItem('k_app_t'); saveApps([]); delete schedules['app_t'];
          return [a, b]}""")
        check('날짜 상세: 회차 못 찾은 기록도 보임(미정·아직 못 받음), 찾은 기록은 그대로',
              got and '시험앱' in got[0] and '미정' in got[0] and '아직 못 받았어요' in got[0] and '일정 없음' not in got[0] and '아직 못 받았어요' not in got[1], got)
        got = await e2("""async()=>{
          saveCustom([{id:7,kind:'show',date:'2026-12-21',time:'18:00',name:'알테르 에고',cast:'이재균, 손지윤',place:'예스24스테이지 3관',price:50500,vendor:'YES24',seatZone:'1',seatNumber:5,color:COLOR_PALETTE[0],photoIds:[]},
                      {id:8,kind:'show',date:'2026-12-22',time:'19:30',name:'레드북',color:COLOR_PALETTE[1],photoIds:[],tentative:true}]);
          await openDay('2026-12-21');
          const row=document.querySelector('#sheet-content .session-row');const t=row.innerText.split(String.fromCharCode(10)).join(' ').split(/ +/).join(' ');
          const btns=[...row.querySelectorAll('button')].map(b=>b.textContent.trim());
          await openCustomForm('2026-12-21',7);
          const f=[document.getElementById('cf-cast').value,document.getElementById('cf-place').value,document.getElementById('cf-price').value,document.getElementById('cf-vendor').value,
                   !document.getElementById('cf-del').hidden, document.getElementById('cf-cancel').hidden];
          setCfState('tent'); await saveCustomEvent();
          const e7=getCustom().find(e=>e.id===7);
          await openDay('2026-12-22'); const tent=document.querySelector('#sheet-content .tk-st.st-tent')?.textContent.trim();
          document.getElementById('ov-detail').classList.remove('open');
          currentYear=2026;currentMonth=11;if(getCalView&&getCalView()!=='month'){} renderCalendar();
          const chips=[...document.querySelectorAll('#cal-grid .sess-card.tentative')].map(c=>c.textContent.replace(/\s+/g,' ').trim());
          window.confirm=()=>true; await openCustomForm('2026-12-21',7); await deleteCustomEvent(7);
          return [t, btns, f, [e7.tentative, e7.cast, e7.place], tent, chips.length, getCustom().length, document.getElementById('ov-custom').classList.contains('open')]}""")
        # 11/29 시안 B: 장소는 첫 줄(시간 옆), 금액·예매처는 출연 아래, 버튼은 첫 줄 오른쪽 '수정' 하나
        check('내 일정 공연 카드: 출연·좌석·장소, 버튼은 수정 하나',
              got and '이재균 · 손지윤' in got[0] and '예매 1열 5번' in got[0] and '18:00 예스24스테이지 3관' in got[0] and '50,500원 · YES24' in got[0] and got[1] == ['수정 ›'], got)
        check('수정 창: 출연·장소·금액·예매처 채움, [삭제] 보이고 [취소] 숨김, 미정 저장', got and got[2] == ['이재균, 손지윤', '예스24스테이지 3관', '50500', 'YES24', True, True] and got[3] == [True, '이재균, 손지윤', '예스24스테이지 3관'], got)
        check('미정: 카드에 [미정], 달력 칩은 점선 2개', got and got[4] == '미정' and got[5] == 2, got)
        check('수정 창에서 삭제하면 지워지고 창이 닫힘', got and got[6] == 1 and got[7] is False, got)
        got = await e2("""async()=>{await ensureCatalog();openExtraRec('2026-12-26','19:00','show_hatshepsut2026','');setXrState('tent');await saveExtraRec();
          const r=extraRecords(recKeyOf('show_hatshepsut2026'))[0];const a=(getAttended()['2026-12-26']||[])[0];return [r&&r.tentative, a&&a.tentative]}""")
        check('허브 예매 기록 창의 미정 → 기록·달력에 미정', got == [True, True], got)
        got = await e2("""(()=>{localStorage.setItem('ikkisup_records',JSON.stringify([{id:'q',date:'2026-12-26',time:'19:00',isBooked:false,status:'관람'}]));
          return (getAttended()['2026-12-26']||[]).filter(r=>r.appId==='app_ikkisup').map(r=>r.tentative)})()""")
        check('전용 앱의 미정(예매 미확정) 기록도 허브에서 미정', got in ([True], []), got)
        got = await e2("""parsePaste('[{"name":"x","date":"2026-12-01","status":"미정"},{"name":"y","date":"2026-12-02"}]').rows.map(r=>r._tent)""")
        check('붙여넣기 "status": "미정"', got == [True, False], got)
        # 전용 페이지 작품도 내 기록이 있으면 [✏️ 수정] → 앱 수정 창(&edit=1) (사용자 에이전트 리뷰 11/20)
        got = await e2("""async()=>{await ensureCatalog();await addPresetById('app_ikkisup');renderFrames();
          const a=getApps().find(x=>x.id==='app_ikkisup');const R=(await fetch(a.scheduleUrl).then(r=>r.json())).filter(r=>r.date>=todayStr)[0];
          localStorage.setItem('ikkisup_records',JSON.stringify([{id:'e1',date:R.date,time:R.time,isBooked:false,status:'관람'}]));
          await openDay(R.date);const b=[...document.querySelectorAll('#sheet-content .ds-add, #sheet-content .ds-go')].map(x=>x.textContent.trim());
          const tk=document.querySelector('#sheet-content .tk-row.tap');tk&&tk.click();const ed=document.getElementById('ov-extra-rec').classList.contains('open')&&_xr.rid==='e1';closeExtraRec();
          jumpToApp('app_ikkisup',R.date,R.time,true);const src=document.getElementById('frame-app_ikkisup').src;switchView('cal');
          return [b, /edit=1/.test(src), ed]}""")
        # 11/29: 표 줄을 누르면 그 표 수정, 동작 줄 '+ 예매 기록'(한 장 더), 첫 줄 오른쪽 '전용 ›' (시안 B)
        check('전용 페이지 작품 내 기록 → 표 줄 누르면 그 표 수정, [+ 예매 기록]·첫 줄 [전용 페이지 ›], 전용 페이지는 &edit=1', got and sorted(got[0][:2]) == sorted(['+ 예매 기록', '전용 페이지 ›']) and got[1] and got[2], got)
        # 버튼 넷(메모·양도 정보 복사·예매 수정·전용 페이지)이 한 줄이면 360~390px 폭에서 '전용 페이지 ›'가 잘렸다 (11/29)
        # 11/29 기록 구조: 양도 정보 복사는 표 줄로 — 표 줄·회차 줄 버튼이 모두 폭 안에
        for w in (360, 390):
            await pg2.set_viewport_size({'width': w, 'height': 844})
            got = await e2("""async()=>{const a=getApps().find(x=>x.id==='app_ikkisup');const R=(await fetch(a.scheduleUrl).then(r=>r.json())).filter(r=>r.date>=todayStr)[0];
              localStorage.setItem('ikkisup_records',JSON.stringify([{id:'e1',date:R.date,time:R.time,isBooked:true,status:''}]));
              await openDay(R.date);const sc=document.getElementById('sheet-content'), cr=Math.min(sc.getBoundingClientRect().right, innerWidth);
              const four=!!sc.querySelector('.tk-row .tk-copy') && [...sc.querySelectorAll('.session-row')].some(r=>r.querySelectorAll('.ds-acts button, .ds-go').length>=3);
              const bad=[...sc.querySelectorAll('button')].filter(x=>x.getBoundingClientRect().right>cr+0.5).map(x=>x.textContent.trim());
              localStorage.removeItem('ikkisup_records');return [four, bad, sc.scrollWidth<=sc.clientWidth]}""")
            check(f'날짜 상세 표 줄 복사 + 회차 버튼 셋이 {w}px 안에 다 보임', got == [True, [], True], got)
        await pg2.set_viewport_size({'width': 390, 'height': 844})
        # 전용 페이지 작품도 허브 기록 창으로 (11/27, 한 번만 볼 작품): 앱 기록 모양으로 저장, 고칠 때 앱 칸(별점 등)은 그대로
        got = await e2("""async()=>{const a=getApps().find(x=>x.id==='app_ikkisup');const rows=(await fetch(a.scheduleUrl).then(r=>r.json())).filter(r=>r.date>=todayStr);
          const R=rows[0], R2=rows.find(r=>r.date!==R.date);
          localStorage.setItem('ikkisup_records',JSON.stringify([{id:'e1',date:R.date,time:R.time,isBooked:false,status:'관람',rating:4,seatFloor:'1층',seatZone:'B',seatNumber:5}]));
          openExtraRec(R.date,R.time,'app_ikkisup','');const shown=[document.querySelector('#xr-floor .seg-btn.on')?.textContent, document.getElementById('xr-zone').value].join(' '), tent=_xr.st==='tent';
          setXrState('book');document.getElementById('xr-price').value='60000';await saveExtraRec();
          const e1=JSON.parse(localStorage.getItem('ikkisup_records')).find(r=>r.id==='e1');
          openExtraRec(R2.date,R2.time,'app_ikkisup','');document.getElementById('xr-zone').value='';document.getElementById('xr-num').value='';await saveExtraRec();
          const n=JSON.parse(localStorage.getItem('ikkisup_records')).find(r=>r.date===R2.date);
          const roleKeys=Object.keys(R2).filter(k=>k!=='date'&&k!=='time');
          localStorage.removeItem('ikkisup_records');
          return [shown,tent,[e1.rating,e1.isBooked,e1.status,e1.seatFloor,e1.seatZone,e1.seatNumber,e1.price],
            n&&[n.isBooked,n.status,n.time===R2.time,roleKeys.every(k=>n[k]===R2[k])]]}""")
        check('전용 페이지 작품 허브 창 기록: 앱 모양·앱 칸 유지', got == ['1층 B', True, [4, True, '관람', '1층', 'B', 5, 60000], [True, '관람', True, True]], got)
        await e2("localStorage.clear()")
        check('페이지 오류 없음 (2)', not errs2, '; '.join(errs2)[:200])

        await pg2.context.close()


# 사용자 리뷰 11/29 'A. 고장' 7개 — 다시 깨질 수 있는 것
async def review1129(b):
    pg3, errs3 = await page(b)
    e3 = pg3.evaluate
    await e3("localStorage.clear()"); await pg3.reload(); await settle(pg3, 2500)
    await e3("ensureCatalog()"); await pg3.wait_for_timeout(500)
    # A1 토스트가 열린 창(날짜 상세) 위에 — 예전엔 z-index 40 이라 창(.overlay 200) 뒤에 깔렸다
    got = await e3("""async()=>{await openDay(todayStr);toast('토스트 검사');await new Promise(r=>setTimeout(r,350));
      const t=document.getElementById('toast');t.style.pointerEvents='auto';const r=t.getBoundingClientRect();
      const hit=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);t.style.pointerEvents='';
      const open=document.getElementById('ov-detail').classList.contains('open');closeOverlays();return [open, hit===t||t.contains(hit)]}""")
    check('A1 토스트가 열린 날짜 창 위에 보임', got == [True, True], got)
    # A2 달력에 없던 전용 페이지 작품(이끼숲) 회차를 예매 기록 → 저장 직후 날짜 창에 캐스팅 (예전: '이 회차 정보를 아직 못 받았어요')
    got = await e3("""async()=>{const id='app_ikkisup';const rows=(_catalogRows[id]||[]).filter(s=>s.date>=todayStr&&getActorFields(s).some(k=>s[k]));
      if(!rows.length) return ['no rows'];const R=rows[0];
      openExtraRec(R.date,R.time||'',id,'');document.getElementById('xr-zone').value='D';document.getElementById('xr-num').value='12';
      await saveExtraRec();await new Promise(r=>setTimeout(r,200));
      const t=document.getElementById('sheet-content').innerText, nm=bareName(R[getActorFields(R).find(k=>R[k])]);
      return [document.getElementById('ov-detail').classList.contains('open'), t.includes('아직 못 받았어요'), t.includes(nm), nm]}""")
    check('A2 새 작품 회차 저장 직후 날짜 창에 캐스팅 (못 받았어요 아님)', got[:3] == [True, False, True], got)
    # A2 망이 멈춰도 저장은 3초쯤에서 끝나고, 찾기에서 받아 둔 회차로 캐스팅이 나온다 (스케줄 요청을 10초 늦춤)
    await e3("localStorage.clear()"); await pg3.reload(); await settle(pg3, 2500)
    await e3("ensureCatalog()"); await pg3.wait_for_timeout(500)
    async def slow(route):
        await asyncio.sleep(10)
        try: await route.continue_()
        except Exception: pass
    await pg3.route('**/ikkisup2026/schedule.json*', slow)
    got = await e3("""async()=>{const id='app_ikkisup';const rows=(_catalogRows[id]||[]).filter(s=>s.date>=todayStr&&getActorFields(s).some(k=>s[k]));
      if(!rows.length) return ['no rows'];const R=rows[0];
      openExtraRec(R.date,R.time||'',id,'');const t0=Date.now();await saveExtraRec();const dt=Date.now()-t0;await new Promise(r=>setTimeout(r,200));
      const t=document.getElementById('sheet-content').innerText, nm=bareName(R[getActorFields(R).find(k=>R[k])]);
      return [dt<4000, document.getElementById('ov-detail').classList.contains('open'), t.includes('아직 못 받았어요'), t.includes(nm), dt]}""")
    await pg3.unroute('**/ikkisup2026/schedule.json*')
    check('A2 스케줄 요청이 10초 늦어도 저장 후 4초 안에 날짜 창에 캐스팅', got[:4] == [True, True, False, True], got)
    await e3("localStorage.clear()"); await pg3.reload(); await settle(pg3, 2500)
    hat = "localStorage.setItem(HUB_NS+'apps', JSON.stringify([{id:'show_hatshepsut2026',name:'하트셉수트',icon:'🌙',color:'#888',kind:'data',scheduleUrl:SITE+'/shows/hatshepsut2026.json',appUrl:'',recordsKey:HUB_NS+'rec_hatshepsut2026'}]))"
    await e3(hat)
    await e3("localStorage.setItem(HUB_NS+'rec_hatshepsut2026', JSON.stringify([{id:'h1',date:'2026-12-26',time:'19:00',show:'하트셉수트',seatZone:'B',seatNumber:3,status:'양도',transferTo:'친구A'}]))")
    await pg3.reload(); await settle(pg3, 6000)
    # A3 (예전: 양도 표에도 날짜 창 '양도 정보 복사') / 양도를 껐다 켜도(저장 사이에 껴도) 받은 사람 그대로
    got = await e3("""async()=>{todayStr='2026-12-01';await openDay('2026-12-26');const btn=document.getElementById('sheet-content').innerHTML.includes('>정보 복사</button>');
      const $=id=>document.getElementById(id);
      openExtraRec('2026-12-26','19:00','show_hatshepsut2026','');const a=$('xr-trans-to').value;
      setXrState('book');const hid=$('xr-trans-to').hidden;setXrState('sold');const b=$('xr-trans-to').value;
      setXrState('book');await saveExtraRec();
      openExtraRec('2026-12-26','19:00','show_hatshepsut2026','');const off=_xr.st==='sold';setXrState('sold');const c=$('xr-trans-to').value;
      await saveExtraRec();const r=extraRecords(recKeyOf('show_hatshepsut2026'))[0];closeOverlays();
      return [btn, a, hid, b, off, c, r.status, r.transferTo]}""")
    # 11/29 시안 B: 양도 표(status '양도')엔 '정보 복사' 없음
    check('A3 양도 표엔 날짜 창 복사 없음 + 양도 껐다 켜도 받은 사람 유지', got == [False, '친구A', True, '친구A', False, '친구A', '양도', '친구A'], got)
    # A4 양도·미정은 하나만 / 둘 다 켜진 채 저장된 옛 기록은 양도로 (11/29: 체크박스 둘 → 상태 하나 고르기, 열고 저장해도 양도만)
    got = await e3("""async()=>{const $=id=>document.getElementById(id);
      localStorage.setItem(HUB_NS+'rec_hatshepsut2026', JSON.stringify([{id:'h1',date:'2026-12-26',time:'19:00',show:'하트셉수트',status:'양도',transferTo:'',tentative:true}]));
      await openDay('2026-12-26');const t=document.getElementById('sheet-content').innerText;const day=[t.includes('양도') && !t.includes('양도 완료'), t.includes('미정')];
      openExtraRec('2026-12-26','19:00','show_hatshepsut2026','');const on=()=>[...document.querySelectorAll('#xr-st .seg-btn.on')].map(x=>x.dataset.st);
      const open=[on().join(),_xr.st==='tent'];
      setXrState('tent');const s1=[_xr.st==='sold',on().join()==='tent',$('xr-trans-to').hidden];
      setXrState('sold');const s2=[on().join()==='sold',_xr.st==='tent',$('xr-trans-to').hidden];
      await saveExtraRec();const r=extraRecords(recKeyOf('show_hatshepsut2026'))[0];
      closeOverlays();return [day, open, s1, s2, [r.status, 'tentative' in r]]}""")
    check('A4 양도·미정 배타 (옛 기록 둘 다 켜짐 → 양도, 저장하면 양도만)', got == [[True, False], ['sold', False], [False, True, True], [True, False, False], ['양도', False]], got)
    # A5 내 일정 삭제는 확인 창 — 취소하면 그대로. 지우기 버튼은 바탕 없는 빨간 글자(기록 창 '기록 삭제'도)
    got = await e3("""async()=>{const $=id=>document.getElementById(id);const oc=window.confirm;let asked='';
      saveCustom([{id:7,kind:'etc',date:'2026-12-21',name:'출장',color:COLOR_PALETTE[0],photoIds:[]}]);await openCustomForm('2026-12-21',7);
      window.confirm=m=>{asked=m;return false};$('cf-del').click();await new Promise(r=>setTimeout(r,100));const kept=getCustom().length;
      const st=el=>{const c=getComputedStyle(el);return [c.backgroundColor,c.color]};const cf=st($('cf-del'));
      window.confirm=()=>true;$('cf-del').click();await new Promise(r=>setTimeout(r,100));const gone=getCustom().length;window.confirm=oc;
      openExtraRec('2026-12-26','19:00','show_hatshepsut2026','');const xr=st($('xr-del'));closeOverlays();
      return [!!asked, kept, gone, cf, xr]}""")
    red = ['rgba(0, 0, 0, 0)', 'rgb(217, 83, 79)']
    check('A5 내 일정 삭제 확인 창(취소하면 안 지워짐), 삭제 버튼 빨간 글자', got == [True, 1, 0, red, red], got)
    # A6 찾기 '작품 이름 + 날짜' — 그 작품 그날 회차 / 없는 날은 한 줄(추가 요청 없음), 별칭도
    got = await e3("""async()=>{await ensureCatalog();todayStr=localYmd();const w=catalog('all').works.find(x=>((x.fullName||'')+x.name).includes('나르치스'));if(!w) return ['no work'];
      const rows=rowsOf(w).filter(s=>s.date>=todayStr);const ds=rows[0].date, n=rows.filter(s=>s.date===ds).length;
      const set=new Set(rowsOf(w).map(s=>s.date));const d=new Date(ds+'T00:00:00');do{d.setDate(d.getDate()+1)}while(set.has(ymd(d)));const no=ymd(d);
      const md=x=>(+x.slice(5,7))+'/'+(+x.slice(8,10));const alias=String(w.alias||'').split(/[\\s,·]+/).filter(Boolean)[0]||'';
      openSearch();await new Promise(r=>setTimeout(r,300));const q=document.getElementById('srch-q');
      const run=v=>{q.value=v;renderSearch();const box=document.getElementById('srch-results');
        return [box.querySelectorAll('.srch-row').length, [...box.querySelectorAll('.srch-row .srch-name')].every(e=>e.textContent.includes(w.icon||'')), box.innerText.includes('추가 요청'), box.innerText.includes('이날은 공연이 없어요')]};
      const a=run('나르치스 '+md(ds)), b=run('나르치스 '+md(no)), c=alias?run(alias+' '+(+ds.slice(5,7))+'월 '+(+ds.slice(8,10))+'일'):'no alias';
      closeSearch();return [n, a, b, c, alias]}""")
    ok6 = isinstance(got, list) and len(got) == 5 and got[1] == [got[0], True, False, False] and got[2] == [0, True, False, True] and got[3] == got[1]
    check("A6 찾기 '작품 날짜': 있는 날은 그날 회차, 없는 날은 '이날은 공연이 없어요' (별칭도)", ok6, got)
    # A7 월 → 주: 보던 달에 오늘이 있으면 오늘이 든 주, 아니면 그 달 1일이 든 주 (시작 요일 따름)
    got = await e3("""(()=>{const res=[];const run=(y,m)=>{localStorage.setItem(CAL_VIEW_KEY,'month');currentYear=y;currentMonth=m;setCalView('week');
        const e=new Date(weekStart);e.setDate(e.getDate()+6);const r=[ymd(weekStart),ymd(e)];localStorage.setItem(CAL_VIEW_KEY,'month');renderCalendar();return r};
      todayStr='2026-11-18';
      for(const ws of ['mon','sun']){setWeekStart('week',ws);res.push(run(2026,10), run(2027,0));}
      setWeekStart('week','mon');todayStr=localYmd();return res})()""")
    check('A7 월→주: 오늘 있는 달은 오늘 주, 아니면 1일이 든 주 (월·일 시작)',
          got == [['2026-11-16', '2026-11-22'], ['2026-12-28', '2027-01-03'], ['2026-11-15', '2026-11-21'], ['2026-12-27', '2027-01-02']], got)
    # A7 왕복: 월→주→월은 보던 달로 (1월 → 12/28–1/3 주 → 1월). 겹치지 않는 주로 옮겼으면 목요일이 든 달
    got = await e3("""(()=>{const back=(y,m,move)=>{localStorage.setItem(CAL_VIEW_KEY,'month');currentYear=y;currentMonth=m;setCalView('week');
        if(move){const w=new Date(weekStart);w.setDate(w.getDate()+7*move);weekStart=w;}
        setCalView('month');return currentYear+'-'+(currentMonth+1)};
      todayStr='2026-11-18';const r=[back(2027,0,0), back(2027,0,1), back(2027,0,5), back(2026,10,0), back(2026,11,0)];todayStr=localYmd();return r})()""")
    check('A7 주→월: 보던 달이 그 주와 겹치면 그 달, 아니면 목요일 달', got == ['2027-1', '2027-1', '2027-2', '2026-11', '2026-12'], got)
    await e3("localStorage.clear()")
    check('페이지 오류 없음 (리뷰 11/29)', not errs3, '; '.join(errs3)[:200])
    await pg3.close()


# 사용자 리뷰 11/29 'B. 기록 구조' 합의 설계 — 표 메모 / 여러 장 / 양도 두 단계 / 관람 기록 / 회차 바꾸기 / 층 / 세기
async def records1129(b):
    pg4, errs4 = await page(b)
    e4 = pg4.evaluate
    async def e4s(js):   # 예전 화면(구현 전)에서는 없는 요소에 걸려 멈춘다 — 멈추지 않고 FAIL 로
        try: return await e4(js)
        except Exception as ex: return 'ERR ' + str(ex).splitlines()[0][:160]
    await e4("localStorage.clear()"); await pg4.reload(); await settle(pg4, 2500)
    await e4("localStorage.setItem(HUB_NS+'apps', JSON.stringify([{id:'show_hatshepsut2026',name:'하트셉수트',icon:'🌙',color:'#888',kind:'data',scheduleUrl:SITE+'/shows/hatshepsut2026.json',appUrl:'',recordsKey:HUB_NS+'rec_hatshepsut2026'}]))")
    await pg4.reload(); await settle(pg4, 5000)
    clip = """window._clip='';try{Object.defineProperty(navigator,'clipboard',{value:{writeText:x=>{window._clip=x;return Promise.resolve()}},configurable:true});}catch(e){}"""
    await e4(clip)
    HK = "HUB_NS+'rec_hatshepsut2026'"
    # 1 메모 칸 = 표 메모 — 그 표의 memo 에 저장, 회차 메모(notes)는 건드리지 않음, 날짜 창 표 줄에 보임
    got = await e4s("""async()=>{todayStr='2026-12-01';const $=id=>document.getElementById(id);
      const n=getNotes();n[noteKeyFor('show_hatshepsut2026','2026-12-26',{time:'19:00'})]={memo:'회차메모',photoIds:[]};saveNotes(n);
      openExtraRec('2026-12-26','19:00','show_hatshepsut2026','');const shown=$('xr-memo').value;
      $('xr-memo').value='표메모A\\n둘째 줄';$('xr-zone').value='B';$('xr-num').value='3';await saveExtraRec();
      const r=extraRecords(recKeyOf('show_hatshepsut2026'))[0];const note=getNotes()['show_hatshepsut2026__2026-12-26__19:00'];
      await openDay('2026-12-26');const tk=[...document.querySelectorAll('#sheet-content .tk-row .tk-memo')].map(x=>x.textContent);
      closeOverlays();return [shown, r.memo, note&&note.memo, tk]}""")
    # 11/29 시안 B: 표 메모는 좌석 줄 아래 두 줄까지(전체 글)
    check('1 기록 창 메모 = 표 메모(그 표 memo), 회차 메모와 따로, 날짜 창 표 줄 아래', got == ['', '표메모A\n둘째 줄', '회차메모', ['표메모A\n둘째 줄']], got)
    # 1 전용 앱 기록: 메모 칸 = 레코드 memo(전용 앱 '감상 메모'), 주 카드 📝 는 표 메모만 있어도
    got = await e4s("""async()=>{await ensureCatalog();await addPresetById('app_ikkisup',true);await loadSeatPlans();
      const a=getApps().find(x=>x.id==='app_ikkisup');const R=(await fetch(a.scheduleUrl).then(r=>r.json())).filter(r=>r.date>='2026-12-01')[0];window._R=R;
      localStorage.setItem('ikkisup_records',JSON.stringify([{id:'k1',date:R.date,time:R.time,isBooked:true,status:'관람',memo:'감상',rating:5,seatFloor:'1층',seatZone:'B',seatNumber:5}]));
      openExtraRec(R.date,R.time,'app_ikkisup','');const shown=document.getElementById('xr-memo').value;
      document.getElementById('xr-memo').value='감상2';await saveExtraRec();const k=JSON.parse(localStorage.getItem('ikkisup_records'))[0];
      localStorage.setItem(CAL_VIEW_KEY,'week');weekStart=sundayOf(new Date(R.date+'T00:00:00'));renderCalendar();
      const card=[...document.querySelectorAll('#cal-week .wk-sess')].find(c=>c.textContent.includes(sessName(a,R)));
      localStorage.setItem(CAL_VIEW_KEY,'month');closeOverlays();return [shown,k.memo,k.rating,!!card&&card.textContent.includes('📝')]}""")
    check("1 전용 앱 기록: 메모 칸 = 레코드 memo(감상 메모), 주 카드에 📝", got == ['감상', '감상2', 5, True], got)
    # 2 두 장 회차 — 표마다 한 줄, 둘째 줄 → 둘째 표 수정, 복사는 그 표 좌석으로, 주 카드 '예매 1 · 미정 1'
    got = await e4s("""async()=>{todayStr='2026-12-01';localStorage.removeItem('ikkisup_records');saveNotes({});
      localStorage.setItem("""+HK+""",JSON.stringify([{id:'h1',date:'2026-12-26',time:'19:00',show:'하트셉수트',seatZone:'B',seatNumber:3,status:'',transferTo:'',memo:'첫 표'},
        {id:'h2',date:'2026-12-26',time:'19:00',show:'하트셉수트',seatZone:'C',seatNumber:15,status:'',transferTo:'',tentative:true,memo:'교환용'}]));
      await openDay('2026-12-26');const rows=[...document.querySelectorAll('#sheet-content .tk-row')];
      const txt=rows.map(r=>r.innerText.replace(/\\s+/g,' ').trim());
      rows[1].querySelector('.tk-copy').click();await new Promise(r=>setTimeout(r,50));const c2=window._clip;
      rows[1].click();const ed=[_xr.rid,document.getElementById('xr-zone').value,document.getElementById('xr-memo').value,document.querySelector('#xr-st .seg-btn.on').dataset.st];
      closeOverlays();await openDay('2026-12-26');document.querySelectorAll('#sheet-content .tk-row')[0].querySelector('.tk-copy').click();await new Promise(r=>setTimeout(r,50));const c1=window._clip;
      const acts=[...document.querySelectorAll('#sheet-content .tk-row')[0].closest('.session-row').querySelectorAll('.ds-acts button')].map(x=>x.textContent.trim());
      closeOverlays();localStorage.setItem(CAL_VIEW_KEY,'week');weekStart=sundayOf(new Date('2026-12-26T00:00:00'));renderCalendar();
      const wk=[...document.querySelectorAll('#cal-week .wk-sess.mine')].map(c=>c.innerText.replace(/\\s+/g,' ')).find(t=>t.includes('하트셉수트'))||'';
      localStorage.setItem(CAL_VIEW_KEY,'month');renderCalendar();
      return [rows.length, txt, ed, c2.endsWith('\\nC열 15번'), c1.endsWith('\\nB열 3번'), acts, wk]}""")
    ok2 = isinstance(got, list) and got[0] == 2 and '첫 표' in got[1][0] and 'B열 3번' in got[1][0] and '미정' in got[1][1] and '교환용' in got[1][1] \
        and got[2] == ['h2', 'C', '교환용', 'tent'] and got[3] and got[4] and got[5] == ['회차 메모', '+ 예매 기록'] and '🎫 예매 1 · 미정 1' in got[6]
    check("2 두 장 회차: 표마다 한 줄 · 둘째 줄 → 둘째 표 · 표마다 복사 · 회차 버튼 하나씩 · 주 카드 '예매 1 · 미정 1'", ok2, got)
    got = await e4s("""async()=>{openExtraRec('2026-12-26','19:00','show_hatshepsut2026','','new');const t=[_xr.rid,document.getElementById('xr-zone').value,document.getElementById('xr-memo').value];
      document.getElementById('xr-zone').value='D';await saveExtraRec();const L=extraRecords(recKeyOf('show_hatshepsut2026'));closeOverlays();
      return [t, L.length, L.map(r=>r.seatZone)]}""")
    check("2 '+ 예매 기록' 은 같은 회차에 새 표 (있던 표 그대로)", got == [[None, '', ''], 3, ['B', 'C', 'D']], got)
    # 3 상태 셋 (12/5 — '양도 예정' 없앰): [예매|미정|양도]. 옛 selling:true 기록은 날짜 창·기록 창 모두 미정, 저장하면 tentative 로 적고 selling·salePrice 지움.
    #   정보 복사는 산 값 그대로. '양도 완료' 글자는 어디에도 없음(진짜 허브와 같은 '양도')
    got = await e4s("""async()=>{const $=id=>document.getElementById(id);const tks=()=>[...document.querySelectorAll('#sheet-content .tk-row .tk-st')].map(x=>x.textContent.trim());
      localStorage.setItem("""+HK+""",JSON.stringify([{id:'h1',date:'2026-12-26',time:'19:00',show:'하트셉수트',seatZone:'B',seatNumber:3,price:77000,status:'',transferTo:'',selling:true,salePrice:70000}]));
      await openDay('2026-12-26');const day0=tks(), dayT0=document.getElementById('sheet-content').innerText;
      document.querySelector('#sheet-content .tk-copy').click();await new Promise(r=>setTimeout(r,50));const c=window._clip;
      openExtraRec('2026-12-26','19:00','show_hatshepsut2026','','h1');
      const btns=[...document.querySelectorAll('#xr-st .seg-btn')].map(x=>x.textContent), st0=_xr.st, on0=document.querySelector('#xr-st .seg-btn.on')?.dataset.st;
      const xrT=document.getElementById('ov-extra-rec').innerText, noSale=!$('xr-sale')&&!$('xr-sale-row');
      await saveExtraRec();const r1=extraRecords(recKeyOf('show_hatshepsut2026'))[0];
      openExtraRec('2026-12-26','19:00','show_hatshepsut2026','','h1');setXrState('sold');const hid=$('xr-trans-to').hidden;
      $('xr-trans-to').value='친구B';await saveExtraRec();const r2=extraRecords(recKeyOf('show_hatshepsut2026'))[0];
      openExtraRec('2026-12-26','19:00','show_hatshepsut2026','','h1');const xrT2=document.getElementById('ov-extra-rec').innerText;
      await openDay('2026-12-26');const day2=tks(), dayT2=document.getElementById('sheet-content').innerText;closeOverlays();
      return [btns, st0, on0, day0, c.endsWith('\\n77,000원'), noSale, [r1.tentative, 'selling' in r1, 'salePrice' in r1, r1.price, r1.status], hid,
        [r2.status, r2.transferTo, 'selling' in r2, 'salePrice' in r2], day2, [dayT0, xrT, xrT2, dayT2].some(t=>t.includes('양도 완료')||t.includes('양도 예정'))]}""")
    check("3 상태 셋 [예매|미정|양도]: 옛 selling 기록 = 날짜 창·기록 창 미정, 저장하면 tentative·selling/salePrice 지움, 복사는 산 값, '양도 완료'·'양도 예정' 글자 없음",
          got == [['예매', '미정', '양도'], 'tent', 'tent', ['미정'], True, True, [True, False, False, 77000, ''], False,
                  ['양도', '친구B', False, False], ['양도'], False], got)
    got = await e4s("""async()=>{const R=window._R;localStorage.setItem('ikkisup_records',JSON.stringify([{id:'k1',date:R.date,time:R.time,isBooked:true,status:'관람',rating:4,selling:true,salePrice:50000}]));
      const a=(getAttended()[R.date]||[]).find(x=>x.rid==='k1');
      openExtraRec(R.date,R.time,'app_ikkisup','','k1');const st=_xr.st;await saveExtraRec();const k=JSON.parse(localStorage.getItem('ikkisup_records'))[0];
      localStorage.removeItem('ikkisup_records');closeOverlays();
      return [[a.tentative,a.transferred,'selling' in a], st, [k.isBooked,k.status,'selling' in k,'salePrice' in k,k.rating]]}""")
    check("3 전용 앱 옛 selling 기록: 미정으로 읽고, 저장하면 isBooked false·status '관람' 그대로·selling/salePrice 지움", got == [[True, False, False], 'tent', [False, '관람', False, False, 4]], got)
    # 4 지난 회차 — 창 제목·버튼 '관람 기록', 상태 첫 칸 '관람'
    got = await e4s("""async()=>{todayStr='2026-12-30';localStorage.setItem("""+HK+""",'[]');
      await openDay('2026-12-26');const row=[...document.querySelectorAll('#sheet-content .session-row')].find(r=>r.querySelector('.session-time').textContent.trim()==='19:00');
      const add=row?[...row.querySelectorAll('.ds-acts .ds-add')].map(x=>x.textContent.trim()):'no row';
      openExtraRec('2026-12-26','19:00','show_hatshepsut2026','');const t=document.getElementById('xr-title').textContent, b0=document.querySelector('#xr-st .seg-btn').textContent;
      await saveExtraRec();openExtraRec('2026-12-26','19:00','show_hatshepsut2026','');const t2=document.getElementById('xr-title').textContent;
      todayStr='2026-12-01';openExtraRec('2026-12-26','19:00','show_hatshepsut2026','');const t3=document.getElementById('xr-title').textContent;closeOverlays();
      return [add, t, b0, t2, t3]}""")
    check("4 지난 회차는 '관람 기록'(버튼·창 제목), 상태 첫 칸 '관람' / 앞으로는 예매", got == [['+ 관람 기록'], '관람 기록', '관람', '관람 기록', '예매 수정'], got)
    # 5 회차 바꾸기 — 그 표만 날짜·시간이 바뀌고 좌석·메모·상태·가격 그대로, 회차 메모는 안 옮김
    got = await e4s("""async()=>{todayStr='2026-12-01';
      localStorage.setItem("""+HK+""",JSON.stringify([{id:'h1',date:'2026-12-26',time:'19:00',show:'하트셉수트',seatZone:'B',seatNumber:3,status:'',transferTo:''},
        {id:'h2',date:'2026-12-26',time:'19:00',show:'하트셉수트',seatZone:'C',seatNumber:15,price:66000,status:'',transferTo:'',tentative:true,memo:'교환용'}]));
      const n=getNotes();n['show_hatshepsut2026__2026-12-26__19:00']={memo:'회차메모',photoIds:[]};saveNotes(n);
      openExtraRec('2026-12-26','19:00','show_hatshepsut2026','','h2');document.getElementById('xr-when').click();
      const box=document.getElementById('xr-sess');const open=!box.hidden, on=box.querySelector('.mc-sess.on')?.innerText.replace(/\\s+/g,' ');
      const DF=/^\\d\\d\\/\\d\\d\\(.\\)/, mcT=[...box.querySelectorAll('.mc-time')].map(x=>x.textContent.trim()), mcOk=mcT.length>0&&mcT.every(t=>DF.test(t));
      const i=_xr.sessList.findIndex(x=>x.date==='2026-12-27'&&x.time==='14:00');box.querySelector('[data-i="'+i+'"]').click();
      const when=document.getElementById('xr-when').textContent;await saveExtraRec();
      const L=extraRecords(recKeyOf('show_hatshepsut2026'));const h1=L.find(r=>r.id==='h1'),h2=L.find(r=>r.id==='h2');const N=getNotes();await new Promise(r=>setTimeout(r,400));closeOverlays();
      renderExtraPage('show_hatshepsut2026');const xpT=[...document.querySelectorAll('#frame-show_hatshepsut2026 .ml-b .ml-d')].map(x=>x.textContent.trim()).filter(Boolean), xpOk=xpT.length>0&&xpT.every(t=>/^\\d\\d\\/\\d\\d.$/.test(t));
      return [open, !!on&&on.includes('12/26(토)')&&on.includes('19:00'), when.includes('12/27') && when.includes('14:00'), [h1.date,h1.time], [h2.date,h2.time,h2.seatZone,h2.seatNumber,h2.price,h2.memo,h2.tentative],
        !!N['show_hatshepsut2026__2026-12-26__19:00'], !N['show_hatshepsut2026__2026-12-27__14:00'], document.getElementById('sheet-date').textContent,
        mcOk||mcT.slice(0,3), xpOk||[xpT.length,xpT.slice(0,3)]]}""")
    check("5 회차 바꾸기: 목록(지금 회차 표시) → 그 표만 옮김, 좌석·메모·상태·가격 그대로, 회차 메모는 그대로 / .mc-time 날짜 'MM/DD(요)'·탭 페이지 날짜 칸 'MM/DD요' (12/5, 12/6 목록 줄)",
          got == [True, True, True, ['2026-12-26', '19:00'], ['2026-12-27', '14:00', 'C', 15, 66000, '교환용', True], True, True, '12/27(일)', True, True], got)
    # 6 층 — 좌석표에 층이 둘 이상인 작품만 '1층 | 2층', 저장은 seatFloor. 표기는 '1층 C열 7번' (열 칸에 '1층 C' 든 옛 기록도)
    got = await e4s("""async()=>{const R=window._R;const $=id=>document.getElementById(id);
      localStorage.setItem('ikkisup_records',JSON.stringify([{id:'k1',date:R.date,time:R.time,isBooked:true,status:'관람',seatFloor:'1층',seatZone:'B',seatNumber:5}]));
      openExtraRec(R.date,R.time,'app_ikkisup','','k1');const f0=[!$('xr-floor').hidden,[...$('xr-floor').querySelectorAll('.seg-btn')].map(x=>x.textContent),$('xr-floor').querySelector('.on')?.textContent,$('xr-zone').value];
      await saveExtraRec();const k0=JSON.parse(localStorage.getItem('ikkisup_records'))[0];
      openExtraRec(R.date,R.time,'app_ikkisup','','new');[...$('xr-floor').querySelectorAll('.seg-btn')].find(x=>x.textContent==='2층').click();$('xr-zone').value='p';$('xr-num').value='7';await saveExtraRec();
      const k1=JSON.parse(localStorage.getItem('ikkisup_records'))[1];
      openExtraRec(R.date,R.time,'app_ikkisup','','new');$('xr-zone').value='1층 C';$('xr-num').value='7';await saveExtraRec();const k2=JSON.parse(localStorage.getItem('ikkisup_records'))[2];
      openExtraRec('2026-12-26','19:00','show_hatshepsut2026','');const df=!$('xr-floor').hidden;closeOverlays();localStorage.removeItem('ikkisup_records');
      return [f0, [k0.seatFloor,k0.seatZone,k0.seatNumber], [k1.seatFloor,k1.seatZone,k1.seatNumber], [k2.seatFloor,k2.seatZone,k2.seatNumber], df,
        fmtSeatRaw({seatFloor:'1층',seatZone:'C',seatNumber:7}), fmtSeatRaw({seatZone:'1층 C',seatNumber:7}), fmtSeatRaw({seatZone:'C',seatNumber:7}), fmtSeatRaw({seatFloor:'B구역',seatZone:'3',seatNumber:5})]}""")
    check("6 층: 층 둘 이상 작품만 '1층|2층' 고르기, seatFloor 로 저장(옛 '1층 C' 입력도), 정보만 작품은 없음, 표기 '1층 C열 7번'",
          got == [[True, ['1층', '2층'], '1층', 'B'], ['1층', 'B', 5], ['2층', 'P', 7], ['1층', 'C', 7], False,
                  '1층 C열 7번', '1층 C열 7번', 'C열 7번', 'B구역 3열 5번'], got)
    # 7 세기 — 회차 기준: 같은 회차 여러 장 = 1, 지난 = 관람, 앞으로 = 예정, 미정 따로, 양도 제외
    got = await e4s("""async()=>{todayStr='2026-12-26';
      localStorage.setItem("""+HK+""",JSON.stringify([
        {id:'a1',date:'2026-12-20',time:'19:00',status:'',transferTo:''},{id:'a2',date:'2026-12-20',time:'19:00',status:'',transferTo:''},
        {id:'b1',date:'2026-12-27',time:'14:00',status:'',transferTo:''},{id:'b2',date:'2026-12-27',time:'14:00',status:'',transferTo:'',tentative:true},
        {id:'c1',date:'2026-12-27',time:'19:00',status:'',transferTo:'',tentative:true},
        {id:'d1',date:'2026-12-31',time:'19:00',status:'양도',transferTo:'x'},{id:'d2',date:'2026-12-31',time:'19:00',status:'',tentative:true,transferTo:''}]));
      const it=statsItems().filter(x=>x.key.startsWith('show_hatshepsut2026'));_stMonth='2026-12';renderStats();
      const sum=document.querySelector('#st-body .st-sum')?.innerText, sub=document.querySelector('#st-body .st-sub')?.innerText;
      return [it.length, it.map(x=>x.ds+' '+x.time+' '+x.skip).sort(), sum, sub]}""")
    check('7 세기: 회차 기준(여러 장=1), 지난=관람·앞으로=예정, 미정 따로, 양도 제외',
          got and got[0] == 4 and got[1] == ['2026-12-20 19:00 ', '2026-12-27 14:00 ', '2026-12-27 19:00 tent', '2026-12-31 19:00 tent'] and got[2] and got[2].startswith('1회 관람 · 예정 1회') and got[3] == '미정 2', got)
    await e4("localStorage.clear()")
    check('페이지 오류 없음 (기록 구조 11/29)', not errs4, '; '.join(errs4)[:200])
    await pg4.close()


# 날짜 상세 시안 B (11/29) — 막대·알약·표 줄 '정보 복사'·표 메모·굵게 규칙·좁은 폭
async def daysheet1129(b):
    pg5, errs5 = await page(b)
    e5 = pg5.evaluate
    async def e5s(js):
        try: return await e5(js)
        except Exception as ex: return 'ERR ' + str(ex).splitlines()[0][:160]
    await e5("localStorage.clear()"); await pg5.reload(); await settle(pg5, 2500)
    await e5("localStorage.setItem(HUB_NS+'apps', JSON.stringify([{id:'show_hatshepsut2026',name:'하트셉수트',icon:'🌙',color:'#d08a2e',kind:'data',scheduleUrl:SITE+'/shows/hatshepsut2026.json',appUrl:'',recordsKey:HUB_NS+'rec_hatshepsut2026'}]))")
    await pg5.reload(); await settle(pg5, 5000)
    HK = "HUB_NS+'rec_hatshepsut2026'"
    LONG = '예매내역서 캡처함 · 입금 확인되면 친구한테 넘기기로 했고 현장 수령은 내가 감. 신분증 꼭 챙기기'
    seed = """localStorage.setItem(""" + HK + """,JSON.stringify([
        {id:'h1',date:'2026-12-26',time:'19:00',show:'하트셉수트',seatZone:'B',seatNumber:3,status:'',transferTo:'',memo:'""" + LONG + """'},
        {id:'h2',date:'2026-12-26',time:'19:00',show:'하트셉수트',seatZone:'C',seatNumber:15,status:'',transferTo:'',tentative:true,memo:'교환용'},
        {id:'s1',date:'2026-12-27',time:'14:00',show:'하트셉수트',seatZone:'G',seatNumber:7,status:'',transferTo:'',selling:true,salePrice:85000},
        {id:'s2',date:'2026-12-27',time:'14:00',show:'하트셉수트',seatZone:'A',seatNumber:8,status:'양도',transferTo:'친구',salePrice:66000}]));
      saveCustom([{id:9,kind:'show',date:'2026-12-26',time:'20:00',name:'알테르 에고',cast:'이재균, 손지윤',place:'예스24스테이지 3관',price:50500,vendor:'YES24',seatZone:'1',seatNumber:5,color:COLOR_PALETTE[0],photoIds:[]}]);"""
    # 막대는 내 기록이 있는 회차만(내 일정은 항상) / '+ 예매 기록'은 표가 있어도 없어도 같은 알약(12/5 사용자 '모양 바꿔줘')
    got = await e5s("""async()=>{todayStr='2026-12-01';""" + seed + """
      await openDay('2026-12-26');const rows=[...document.querySelectorAll('#sheet-content .session-row')];
      const by=t=>rows.find(r=>r.querySelector('.session-time')?.textContent.trim()===t);
      const bar=r=>{const c=getComputedStyle(r,'::before');return c.content!=='none'&&c.width==='3px'};
      const add=r=>{const x=r&&r.querySelector('.ds-add');return x?[x.textContent.trim(),x.classList.contains('pill')]:null};
      const go=r=>r&&r.querySelector('.ds-go')?.textContent.trim();
      const r15=by('15:00'),r19=by('19:00'),r20=by('20:00');
      return [rows.length, [bar(r15),bar(r19),bar(r20)], [add(r15),add(r19),add(r20)], go(r20), !!r20&&!r20.querySelector('.ds-acts'),
        !!r15&&r15.querySelector('.ds-venue')?.textContent.trim(), r20&&r20.querySelector('.ds-venue')?.textContent.trim()]}""")
    check("시안B 막대는 기록 있는 회차만(내 일정은 항상), '+ 예매 기록'은 늘 알약, 내 일정은 '수정'·동작 줄 없음, 공연장",
          got == [3, [False, True, True], [['+ 예매 기록', True], ['+ 예매 기록', True], None], '수정 ›', True, '예스24아트원 2관', '예스24스테이지 3관'], got)
    # 표 줄 '정보 복사' — 앞으로의 예매·미정만 (양도·지난 회차·내 일정은 없음), 상태 글자. 옛 selling 기록은 미정, 양도가 칸 없음(12/5)
    got = await e5s("""async()=>{todayStr='2026-12-01';""" + seed + """
      const tk=async ds=>{await openDay(ds);return [...document.querySelectorAll('#sheet-content .tk-row')].map(r=>[r.querySelector('.tk-st')?.textContent.trim(),
        r.querySelector('.tk-seat')?.textContent.trim(), r.querySelector('.tk-price')?.textContent.trim()||'', r.querySelector('.tk-copy')?.textContent.trim()||''])};
      const a=await tk('2026-12-26'), c=await tk('2026-12-27');todayStr='2026-12-30';const p=await tk('2026-12-26');todayStr='2026-12-01';closeOverlays();
      return [a,c,p]}""")
    check("시안B 표 줄 '정보 복사'는 앞으로의 예매·미정에만 (양도·지난 회차·내 일정 없음), 옛 양도 예정은 미정",
          got == [[['예매', 'B열 3번', '', '정보 복사'], ['미정', 'C열 15번', '', '정보 복사'], ['예매', '1열 5번', '', '']],
                  [['미정', 'G열 7번', '', '정보 복사'], ['양도', 'A열 8번', '→ 친구', '']],
                  [['관람', 'B열 3번', '', ''], ['미정', 'C열 15번', '', ''], ['관람', '1열 5번', '', '']]], got)
    # 표 메모 — 좌석 줄 아래 전체 폭, 두 줄까지, 없으면 줄 없음 / 표 줄 누르면 그 표 수정
    got = await e5s("""async()=>{todayStr='2026-12-01';""" + seed + """
      await openDay('2026-12-26');const rows=[...document.querySelectorAll('#sheet-content .tk-row')];
      const m=rows.map(r=>r.querySelector('.tk-memo'));const cs=m[0]&&getComputedStyle(m[0]);
      const lh=cs?parseFloat(cs.lineHeight):0, h=m[0]?m[0].getBoundingClientRect().height:0;
      const seatR=rows[0].querySelector('.tk-seat').getBoundingClientRect(), memR=m[0]?m[0].getBoundingClientRect():{top:0};
      rows[1].click();const ed=_xr&&_xr.rid;closeOverlays();
      return [m.map(x=>x?x.textContent:null), h>lh*1.5&&h<=lh*2.2, memR.top>seatR.top+seatR.height/2, ed]}""")
    check('시안B 표 메모: 좌석 줄 아래 두 줄까지(전체 글), 없으면 줄 없음, 표 줄 누르면 그 표 수정',
          got == [[LONG, '교환용', None], True, True, 'h2'], got)
    # 11/29 사용자 지적: 표 줄을 누를 수 있다는 표시 — 줄 오른쪽 끝 회색 '수정 ›'(정보 복사 뒤), 내 일정 표 줄엔 없음(첫 줄 '수정')
    got = await e5s("""async()=>{todayStr='2026-12-01';""" + seed + """
      const day=async ds=>{await openDay(ds);const rows=[...document.querySelectorAll('#sheet-content .session-row')];
        const by=t=>rows.find(r=>r.querySelector('.session-time')?.textContent.trim()===t);
        const ed=r=>r?[...r.querySelectorAll('.tk-row')].map(k=>{const e=k.querySelector('.tk-edit');if(!e)return null;
          const c=getComputedStyle(e), cp=k.querySelector('.tk-copy');return [e.textContent.trim(), parseInt(c.fontWeight)<600, !cp||cp.getBoundingClientRect().right<=e.getBoundingClientRect().left+0.5]}):'no row';
        return [ed(by('19:00')), ed(by('20:00'))]};
      const a=await day('2026-12-26');todayStr='2026-12-30';const p=await day('2026-12-26');todayStr='2026-12-01';closeOverlays();return [a,p]}""")
    check("표 줄 오른쪽 '수정 ›'(정보 복사 뒤·굵게 아님), 내 일정 표 줄엔 없음 (앞으로·지난 날)",
          got == [[[['수정 ›', True, True], ['수정 ›', True, True]], [None]],
                  [[['수정 ›', True, True], ['수정 ›', True, True]], [None]]], got)
    # 굵게 = 관심 배우 중 필터에서 켜 둔 배우, 첫공·막공은 이름 뒤 작은 글자 (castHtml 쓰는 모든 곳)
    got = await e5s("""async()=>{const mk=(d,t,a,b)=>({date:d,time:t,r1:a,r2:b});
      const rows=[mk('2026-12-01','20:00','가','나'),mk('2026-12-02','20:00','다','나'),mk('2026-12-03','20:00','가','다'),mk('2026-12-04','20:00','가','나')];
      const w={id:'show_fltest',kind:'data'};schedules[w.id]=rows;dataInfo[w.id]={endDate:'2026-12-04',roles:[{key:'r1'},{key:'r2'}]};
      const txt=h=>{const d=document.createElement('div');d.innerHTML=h;d.querySelectorAll('b').forEach(x=>x.textContent='*'+x.textContent+'*');
        d.querySelectorAll('.fl-tag').forEach(x=>x.textContent='('+x.textContent+')');return d.textContent.replace(/\\s+/g,' ')};
      saveHearts({works:[],actors:['나']});saveFilter({v:3,offWorks:[],offActors:[],off:[]});const on=rows.map(r=>txt(castHtml(w,r)));
      saveFilter({v:3,offWorks:[],offActors:['나'],off:[]});const off=rows.map(r=>txt(castHtml(w,r)));
      const tag=(()=>{const d=document.createElement('div');d.innerHTML=castHtml(w,rows[0]);document.body.appendChild(d);const t=d.querySelector('.fl-tag');
        const c=t&&getComputedStyle(t);const r=c?[c.fontSize,c.fontWeight]:null;d.remove();return r})();
      saveHearts({works:[],actors:[]});saveFilter({v:3,offWorks:[],offActors:[],off:[]});delete schedules[w.id];delete dataInfo[w.id];return [on,off,tag]}""")
    check('굵게 = 켜 둔 관심 배우, 첫공·막공은 이름 뒤 작은 회색 글자',
          got == [['가 (첫공) · *나* (첫공)', '다 (첫공) · *나*', '가 · 다 (막공)', '가 (막공) · *나* (막공)'],
                  ['가 (첫공) · 나 (첫공)', '다 (첫공) · 나', '가 · 다 (막공)', '가 (막공) · 나 (막공)'], ['11px', '400']], got)
    # 360·390px 에서 넘침 없음 — 표 줄·동작 줄·머리가 모두 폭 안에
    for w in (360, 390):
        await pg5.set_viewport_size({'width': w, 'height': 844})
        got = await e5s("""async()=>{todayStr='2026-12-01';""" + seed + """
          await openDay('2026-12-26');const sh=document.getElementById('sheet-detail'), sc=document.getElementById('sheet-content');
          const cr=Math.min(sh.getBoundingClientRect().right, innerWidth);
          const bad=[...sh.querySelectorAll('button, .tk-seat, .tk-st, .session-name, .ds-venue')].filter(x=>x.getBoundingClientRect().right>cr+0.5).map(x=>x.textContent.trim());
          const x=document.getElementById('sheet-close');const xr=x?x.getBoundingClientRect():null;closeOverlays();
          return [bad, sc.scrollWidth<=sc.clientWidth, xr?[Math.round(xr.width),Math.round(xr.height)]:null]}""")
        check(f'시안B 날짜 상세 {w}px 넘침 없음, 닫기 40×40', got == [[], True, [40, 40]], got)
    await pg5.set_viewport_size({'width': 390, 'height': 844})
    await e5("localStorage.clear()")
    check('페이지 오류 없음 (날짜 상세 11/29)', not errs5, '; '.join(errs5)[:200])
    await pg5.close()


# 날짜 상세 양도 줄 (11/29 결정) — 받은 사람(transferTo)이 있으면 세 번째 칸에 '→ 이름'(escape), 없으면 빈 칸. 옛 양도 예정은 미정(12/5 양도가 칸 없앰)
async def dsrecv1129(b):
    pg, errs = await page(b)
    ev = pg.evaluate
    async def evs(js):
        try: return await ev(js)
        except Exception as ex: return 'ERR ' + str(ex).splitlines()[0][:160]
    await ev("localStorage.clear()"); await pg.reload(); await settle(pg, 2500)
    await ev("localStorage.setItem(HUB_NS+'apps', JSON.stringify([{id:'show_hatshepsut2026',name:'하트셉수트',icon:'🌙',color:'#d08a2e',kind:'data',scheduleUrl:SITE+'/shows/hatshepsut2026.json',appUrl:'',recordsKey:HUB_NS+'rec_hatshepsut2026'}]))")
    await pg.reload(); await settle(pg, 5000)
    got = await evs("""async()=>{todayStr='2026-12-01';
      localStorage.setItem(HUB_NS+'rec_hatshepsut2026',JSON.stringify([
        {id:'s1',date:'2026-12-27',time:'14:00',show:'하트셉수트',seatZone:'G',seatNumber:7,status:'',transferTo:'',selling:true,salePrice:85000},
        {id:'s2',date:'2026-12-27',time:'14:00',show:'하트셉수트',seatZone:'A',seatNumber:8,status:'양도',transferTo:'<b>친구</b>',salePrice:66000},
        {id:'s3',date:'2026-12-27',time:'14:00',show:'하트셉수트',seatZone:'A',seatNumber:9,status:'양도',transferTo:'',salePrice:70000}]));
      await openDay('2026-12-27');
      const rows=[...document.querySelectorAll('#sheet-content .tk-row')].map(r=>{const p=r.querySelector('.tk-price');
        return [r.querySelector('.tk-st')?.textContent.trim(), r.querySelector('.tk-seat')?.textContent.trim(), p?p.textContent.trim():null, p?p.children.length:-1]});
      todayStr='2026-12-30';await openDay('2026-12-27');
      const past=[...document.querySelectorAll('#sheet-content .tk-row .tk-price')].map(p=>p.textContent.trim());
      todayStr='2026-12-01';closeOverlays();return [rows,past]}""")
    check("양도 줄: 받은 사람 있으면 '→ 이름'(가격 없음·escape), 없으면 빈 칸, 옛 양도 예정은 미정 (지난 날도)",
          got == [[['미정', 'G열 7번', '', 0], ['양도', 'A열 8번', '→ <b>친구</b>', 0], ['양도', 'A열 9번', '', 0]],
                  ['', '→ <b>친구</b>', '']], got)
    await ev("localStorage.clear()")
    check('페이지 오류 없음 (양도 받은 사람)', not errs, '; '.join(errs)[:200])
    await pg.close()


# 11/29 합의 세 가지 — 정보 복사 글 형식 / 달력 월 칩 공연 내 일정 이모지 없음 / 내 일정 폼에서 회차 고르면 기록 칸
async def form1129(b):
    pg6, errs6 = await page(b)
    e6 = pg6.evaluate
    async def e6s(js):
        try: return await e6(js)
        except Exception as ex: return 'ERR ' + str(ex).splitlines()[0][:160]
    await e6("localStorage.clear()"); await pg6.reload(); await settle(pg6, 2500)
    await e6("localStorage.setItem(HUB_NS+'apps', JSON.stringify([{id:'show_hatshepsut2026',name:'하트셉수트',icon:'🌙',color:'#d08a2e',kind:'data',scheduleUrl:SITE+'/shows/hatshepsut2026.json',appUrl:'',recordsKey:HUB_NS+'rec_hatshepsut2026'}]))")
    await pg6.reload(); await settle(pg6, 5000)
    await e6("""window._clip='';try{Object.defineProperty(navigator,'clipboard',{value:{writeText:x=>{window._clip=x;return Promise.resolve()}},configurable:true});}catch(e){}""")
    HK = "HUB_NS+'rec_hatshepsut2026'"
    # 1 복사 글 — 산 값(옛 selling·salePrice 는 무시, 12/5) / 좌석·가격 없으면 줄 생략 / 토스트
    got = await e6s("""async()=>{todayStr='2026-12-01';
      localStorage.setItem(""" + HK + """,JSON.stringify([
        {id:'h1',date:'2026-12-26',time:'19:00',show:'하트셉수트',seatZone:'B',seatNumber:3,price:70000,status:'',transferTo:''},
        {id:'h2',date:'2026-12-26',time:'19:00',show:'하트셉수트',seatZone:'C',seatNumber:15,price:77000,status:'',transferTo:'',selling:true,salePrice:70000},
        {id:'h3',date:'2026-12-26',time:'19:00',show:'하트셉수트',seatZone:'D',seatNumber:1,price:70000,status:'',transferTo:'',selling:true,salePrice:70000},
        {id:'h4',date:'2026-12-26',time:'19:00',show:'하트셉수트',status:'',transferTo:''}]));
      const cp=async(id,ds,t,rid)=>{window._clip='';copyEvTransfer(id,ds,t,'',rid);await new Promise(r=>setTimeout(r,50));return window._clip};
      const out=[];for(const r of ['h1','h2','h3','h4']) out.push(await cp('show_hatshepsut2026','2026-12-26','19:00',r));
      const toastTxt=document.getElementById('toast').textContent;
      await ensureCatalog();await addPresetById('app_ikkisup',true);await loadSeatPlans();
      const a=getApps().find(x=>x.id==='app_ikkisup');const R=(await fetch(a.scheduleUrl).then(r=>r.json())).filter(r=>r.date>='2026-12-01')[0];
      localStorage.setItem('ikkisup_records',JSON.stringify([
        {id:'k1',date:R.date,time:R.time,isBooked:true,status:'관람',seatFloor:'1층',seatZone:'B',seatNumber:3,price:70000,discountType:'조기예매 할인'},
        {id:'k2',date:R.date,time:R.time,isBooked:true,status:'관람',seatFloor:'2층',seatZone:'A',seatNumber:9,price:66000,discountType:''},
        {id:'k3',date:R.date,time:R.time,isBooked:true,status:'관람',seatFloor:'1층',seatZone:'C',seatNumber:2,price:70000,discountType:'조기예매 할인',selling:true,salePrice:60000}]));
      const k=[];for(const r of ['k1','k2','k3']) k.push(await cp('app_ikkisup',R.date,R.time,r));
      localStorage.removeItem('ikkisup_records');return [out,toastTxt,k]}""")
    H = '뮤지컬 하트셉수트\n12/26(토) 19:00\n전성민 여은\n'
    ok = isinstance(got, list) and got[0] == [H + 'B열 3번\n70,000원', H + 'C열 15번\n77,000원', H + 'D열 1번\n70,000원', H.rstrip('\n')]
    check('복사 글: 산 값(옛 양도가 무시)·좌석 정확·없는 줄 생략 (11/29, 12/5)', ok, got if not ok else '')
    check("복사 토스트 '정보가 복사됐어요'", isinstance(got, list) and '정보가 복사됐어요' in got[1] and '양도' not in got[1], got[1] if isinstance(got, list) else got)
    k = got[2] if isinstance(got, list) else ['', '', '']
    ok = k[0].startswith('뮤지컬 이끼숲\n') and k[0].endswith('\n1층 B열 3번\n조기예매 할인 70,000원') and '\n\n' not in k[0] and '양도' not in k[0] \
        and k[1].endswith('\n2층 A열 9번\n66,000원') and k[2].endswith('\n1층 C열 2번\n조기예매 할인 70,000원')
    check('복사 글: 전용 앱 할인권종 이름 + 산 값, 할인 없으면 값만, 옛 양도가는 무시', ok, k)
    await e6("localStorage.removeItem(" + HK + ")")

    # 2 달력 월 칩 — 공연 내 일정은 이모지 없이(고른 아이콘도), 기타는 아이콘. 주 보기는 그대로
    got = await e6s("""async()=>{saveCustom([
        {id:1,kind:'show',date:'2026-12-05',time:'19:00',name:'가상 콘서트',icon:'🎤',color:COLOR_PALETTE[0],photoIds:[]},
        {id:2,kind:'show',date:'2026-12-05',time:'14:00',name:'지방 공연',color:COLOR_PALETTE[1],photoIds:[]},
        {id:3,kind:'etc',date:'2026-12-05',time:'12:00',name:'점심 약속',icon:'🍽️',color:COLOR_PALETTE[2],photoIds:[]}]);
      currentYear=2026;currentMonth=11;localStorage.setItem(CAL_VIEW_KEY,'month');renderCalendar();
      const m=[...document.querySelectorAll('#cal-grid .sess-card-name')].map(x=>x.textContent.trim());
      localStorage.setItem(CAL_VIEW_KEY,'week');weekStart=sundayOf(new Date('2026-12-05T00:00:00'));renderCalendar();
      const w=[...document.querySelectorAll('#cal-week .wk-app')].map(x=>x.textContent.trim());
      localStorage.setItem(CAL_VIEW_KEY,'month');renderCalendar();return [m,w]}""")
    ok = isinstance(got, list) and '가상 콘서트' in got[0] and '지방 공연' in got[0] and '🍽️ 점심 약속' in got[0] and not any('🎤' in x or '🎭' in x for x in got[0]) \
        and '🎤 가상 콘서트' in got[1]
    check('달력 월 칩: 공연 내 일정은 이모지 없음(고른 아이콘도)·기타는 아이콘, 주 보기는 그대로', ok, got)
    await pg6.screenshot(path=os.path.join(OUT, 'chips_1129.png'))
    await e6("saveCustom([]);renderCalendar()")

    # 3 내 일정 폼 — 등록 작품 회차를 고르면 같은 창에서 기록 칸, 풀면 내 일정 칸, 저장 형식은 기록 창과 같음
    vis = "const vis=id=>{const e=document.getElementById(id);return !!e&&e.offsetParent!==null&&!!e.closest('.overlay.open')};"   # 닫힌 창(visibility)도 offsetParent 가 있다
    got = await e6s("""async()=>{""" + vis + """todayStr='2026-12-01';await openCustomForm('2026-12-26');await ensureCatalog();
      const $=id=>document.getElementById(id);$('cf-name').value='하셉';cfNameInput();await pickCfWork('show_hatshepsut2026');
      $('cf-time').value='';renderCfSess();
      $('cf-seat-zone').value='C';$('cf-seat-num').value='4';$('cf-price').value='77000';$('cf-comment').value='첫 관람';
      const before=[$('custom-form-title').textContent, vis('cf-icons'), vis('cf-cast'), vis('cf-place'), vis('xr-st'), !!$('cf-sess-info')];
      return before}""")
    check('폼: 회차 고르기 전은 내 일정 칸', got == ['내 일정 추가', True, True, True, False, False], got)
    await pg6.wait_for_timeout(600)   # 창이 올라오는 동안 찍히지 않게
    await pg6.screenshot(path=os.path.join(OUT, 'form_before_1129.png'), full_page=False)
    got = await e6s("""async()=>{""" + vis + """const $=id=>document.getElementById(id);
      [...document.querySelectorAll('#cf-sess .chips button')].find(b=>b.textContent==='19:00').click();await new Promise(r=>setTimeout(r,200));
      return [$('custom-form-title').textContent, vis('cf-icons'), vis('cf-cast'), vis('cf-place'), vis('cf-seat-zone'), vis('cf-colors'),
        vis('xr-st'), !!$('xr-st').closest('#ov-custom'), [...document.querySelectorAll('#xr-st .seg-btn')].map(x=>x.textContent),
        ($('cf-sess-info')||{}).textContent||'', [$('xr-zone').value,$('xr-num').value,$('xr-price').value,$('xr-memo').value], $('cf-sess').innerText.includes('저장돼요')]}""")
    ok = isinstance(got, list) and got[:8] == ['예매 기록', False, False, False, False, False, True, True] and got[8] == ['예매', '미정', '양도'] \
        and got[9].startswith('전성민 · 여은 · ') and '예스24' in got[9] and got[10] == ['C', '4', '77000', '첫 관람'] and not got[11]
    check('폼: 회차 고르면 같은 창에 기록 칸(제목 예매 기록)·읽기 전용 캐스팅 줄·적은 값 옮김', ok, got)
    await e6("document.getElementById('sheet-custom').scrollTop=0")
    await pg6.screenshot(path=os.path.join(OUT, 'form_after_1129.png'), full_page=False)
    await e6("document.getElementById('sheet-custom').scrollTop=9999")
    await pg6.screenshot(path=os.path.join(OUT, 'form_after_1129_bottom.png'), full_page=False)
    got = await e6s("""async()=>{""" + vis + """const $=id=>document.getElementById(id);
      $('xr-zone').value='D';$('xr-memo').value='둘째';
      [...document.querySelectorAll('#cf-sess .chips button')].find(b=>b.textContent==='19:00').click();await new Promise(r=>setTimeout(r,200));
      return [$('custom-form-title').textContent, vis('cf-icons'), vis('cf-cast'), vis('xr-st'), $('xr-fields').parentElement.id, $('cf-seat-zone').value, $('cf-comment').value, $('cf-time').value]}""")
    check('폼: 같은 회차 버튼 다시 누르면 내 일정 칸으로(적은 값 돌려줌)', got == ['내 일정 추가', True, True, False, 'xr-slot', 'D', '둘째', ''], got)
    # 저장 형식 = 기록 창 저장과 같은 모양 (id·updatedAt 빼고), 내 일정은 안 생김
    got = await e6s("""async()=>{const $=id=>document.getElementById(id);
      [...document.querySelectorAll('#cf-sess .chips button')].find(b=>b.textContent==='19:00').click();await new Promise(r=>setTimeout(r,200));
      $('xr-zone').value='C';$('xr-num').value='4';$('xr-price').value='77000';$('xr-memo').value='첫 관람';setXrState('tent');
      await saveCustomEvent();await new Promise(r=>setTimeout(r,300));
      const a=extraRecords(recKeyOf('show_hatshepsut2026'));const formOpen=$('ov-custom').classList.contains('open');
      localStorage.removeItem(""" + HK + """);
      openExtraRec('2026-12-26','19:00','show_hatshepsut2026','','new');
      $('xr-zone').value='C';$('xr-num').value='4';$('xr-price').value='77000';$('xr-memo').value='첫 관람';setXrState('tent');
      await saveExtraRec();const b2=extraRecords(recKeyOf('show_hatshepsut2026'));closeOverlays();
      const strip=r=>{const o={...r};delete o.id;delete o.updatedAt;return JSON.stringify(Object.keys(o).sort().map(k=>[k,o[k]]))};
      const res=[a.length, b2.length, a[0]&&strip(a[0])===strip(b2[0]), a[0]&&[a[0].seatZone,a[0].seatNumber,a[0].price,a[0].memo,a[0].tentative,'selling' in a[0],a[0].status], getCustom().length, formOpen];
      localStorage.removeItem(""" + HK + """);return res}""")
    check('폼: 회차 기록 저장 형식이 기록 창과 같음(표 메모·미정 tentative, selling 없음), 내 일정 안 생김', got == [1, 1, True, ['C', 4, 77000, '첫 관람', True, False, ''], 0, False], got)
    # 지난 회차면 '관람 기록'·첫 칸 '관람' / 캐스팅 없는 회차는 '캐스팅 미정'
    got = await e6s("""async()=>{const $=id=>document.getElementById(id);todayStr='2026-12-30';await openCustomForm('2026-12-26');
      $('cf-name').value='하셉';cfNameInput();await pickCfWork('show_hatshepsut2026');$('cf-time').value='';renderCfSess();
      [...document.querySelectorAll('#cf-sess .chips button')].find(b=>b.textContent==='19:00').click();await new Promise(r=>setTimeout(r,200));
      const r=[$('custom-form-title').textContent, document.querySelector('#xr-st .seg-btn').textContent,
        cfSessInfo(catalog('all').works.find(w=>w.id==='show_hatshepsut2026'),{date:'2026-12-26',time:'19:00'}).startsWith('캐스팅 미정')];
      closeCustomForm();todayStr='2026-12-01';return r}""")
    check("폼: 지난 회차는 '관람 기록'·첫 칸 '관람', 캐스팅 없으면 '캐스팅 미정'", got == ['관람 기록', '관람', True], got)
    # 맞는 회차가 없으면 내 일정 칸 그대로 → 내 일정(공연)으로 저장
    got = await e6s("""async()=>{""" + vis + """const $=id=>document.getElementById(id);todayStr='2026-12-01';saveCustom([]);
      await openCustomForm('2026-12-26');$('cf-name').value='하셉';cfNameInput();await pickCfWork('show_hatshepsut2026');
      $('cf-time').value='21:30';renderCfSess();await new Promise(r=>setTimeout(r,200));
      const st=[$('custom-form-title').textContent, vis('cf-icons'), vis('xr-st')];$('cf-seat-zone').value='E';
      await saveCustomEvent();await new Promise(r=>setTimeout(r,300));
      const c=getCustom().map(e=>[e.kind,e.name,e.time,e.seatZone]);const recs=extraRecords(recKeyOf('show_hatshepsut2026')).length;saveCustom([]);
      return [st, c, recs]}""")
    check('폼: 맞는 회차 없으면 내 일정 칸 그대로 → 내 일정(공연)으로 저장', got == [['내 일정 추가', True, False], [['show', '하트셉수트', '21:30', 'E']], 0], got)
    # 전용 앱(좌석표 있는 작품)도 같은 기록 칸 — 앱 기록 모양(isBooked·status '관람'·층)
    got = await e6s("""async()=>{""" + vis + """const $=id=>document.getElementById(id);await addPresetById('app_ikkisup',true);await loadSeatPlans();
      const a=getApps().find(x=>x.id==='app_ikkisup');const R=(await fetch(a.scheduleUrl).then(r=>r.json())).filter(r=>r.date>='2026-12-01')[0];
      localStorage.removeItem('ikkisup_records');await openCustomForm(R.date);$('cf-name').value='이끼';cfNameInput();await pickCfWork('app_ikkisup');
      $('cf-time').value=R.time;renderCfSess();await new Promise(r=>setTimeout(r,300));
      const st=[$('custom-form-title').textContent, vis('xr-st'), vis('xr-floor')];
      if(_xr.floors) _xr.floor=_xr.floors[0];$('xr-zone').value='B';$('xr-num').value='5';await saveCustomEvent();await new Promise(r=>setTimeout(r,300));
      const k=JSON.parse(localStorage.getItem('ikkisup_records')||'[]');localStorage.removeItem('ikkisup_records');
      return [st, k.map(r=>[r.isBooked,r.status,r.seatFloor,r.seatZone,r.seatNumber])]}""")
    check('폼: 전용 앱 회차도 기록 칸(층)·앱 기록 모양으로 저장', isinstance(got, list) and got[0][:2] == ['예매 기록', True] and len(got[1]) == 1 and got[1][0][:2] == [True, '관람'] and got[1][0][3:] == ['B', 5], got)
    await e6("localStorage.clear()")
    check('페이지 오류 없음 (11/29 합의 세 가지)', not errs6, '; '.join(errs6)[:200])
    await pg6.close()


# 찾기 카드 작은 달력 — 사용자 안 (11/29): 버튼 둘 [달력으로 보기][내 일정과 비교], 숫자 작품색 굵게, 비교 때만 이모지 줄, 범례, 날짜 알약
async def mcal1129(b):
    pg7, errs7 = await page(b)
    e7 = pg7.evaluate
    async def e7s(js):
        try: return await e7(js)
        except Exception as ex: return 'ERR ' + str(ex).splitlines()[0][:160]
    await e7("localStorage.removeItem(MYCAL_KEY); localStorage.removeItem(MYMINE_KEY)")
    await e7("openSearch()"); await settle(pg7, 1500)
    # 앞으로 회차가 두 작품 이상인 배우 / 한 작품뿐인 배우
    who = await e7s("""async()=>{await ensureCatalog(); const acts=new Map(); catalog('all').works.forEach(w=>rowsOf(w).forEach(s=>{if(s.date<todayStr)return; getActorFields(s).forEach(k=>{const n=s[k]; if(!n)return; if(!acts.has(n))acts.set(n,new Set()); acts.get(n).add(w.id)})}));
      const multi=[...acts.entries()].find(([n,ws])=>ws.size>1), one=[...acts.entries()].find(([n,ws])=>ws.size===1);
      return [multi&&multi[0], one&&one[0]]}""")
    multi, one = (who if isinstance(who, list) else [None, None])
    # 12/1: '내 일정' 칩 + 알약 [목록|달력] — 상태 [알약 칸 수, 켠 칸, 칩 켬, 달력, 비교]. 칩은 보기와 따로(목록으로 가도 그대로)
    tg = """(()=>{const b=[...document.querySelectorAll('.mc-seg button')], c=document.querySelector('.mc-mine');return [b.length, b.findIndex(x=>x.classList.contains('on')), !!c&&c.classList.contains('on'), !!document.querySelector('.mycal'), !!document.querySelector('.mycal.cmp')]})()"""
    click = lambda i: e7s(f"(()=>{{const b=document.querySelectorAll('.mc-seg button')[{i}]; if(b) b.click(); return !!b}})()")
    chip = lambda: e7s("(()=>{const c=document.querySelector('.mc-mine'); if(c) c.click(); return !!c})()")
    await e7s(f"pickSearch('actor', {json.dumps(multi)})")
    st = [await e7s(tg)]
    await click(1); st.append(await e7s(tg))          # 달력
    await chip(); st.append(await e7s(tg))            # 내 일정 켬 = 달력 + 비교
    await click(0); st.append(await e7s(tg))          # 목록 — 칩은 그대로
    await click(1); st.append(await e7s(tg))          # 다시 달력 — 비교 그대로
    await chip(); st.append(await e7s(tg))            # 내 일정 끔
    check("작은 달력: '내 일정' 칩 + 알약 [목록|달력] 상태(칩은 보기와 따로, 목록으로 가도 그대로)", st == [
        [2, 0, False, False, False], [2, 1, False, True, False], [2, 1, True, True, True],
        [2, 0, True, False, False], [2, 1, True, True, True], [2, 1, False, True, False]], st)
    # 알약은 달력 머리줄('‹ 달 ›' 오른쪽, 12/1 시안 C). 칸 높이는 달력·+ 내 일정 같음(이모지 줄이 늘 있음, 숫자 위치 안 바뀜), 상자는 작게(≤ 80 + 줄×50)
    sz = """(()=>{const hd=document.querySelector('.mycal .mc-hd'), two=document.querySelector('.mc-seg'), chip=document.querySelector('.mycal .mc-hd .mc-mine'), box=document.querySelector('.mycal'), d=document.querySelector('.mycal .mc-day');
      const rows=Math.ceil(document.querySelectorAll('.mycal .mc-grid > *:not(em)').length/7);
      return [!!hd && !!two && hd.contains(two) && !!chip, two ? two.querySelectorAll('button').length : 0, d ? Math.round(d.getBoundingClientRect().height) : null,
        box ? Math.round(box.getBoundingClientRect().height) : null, rows]})()"""
    a = await e7s(sz); await chip(); c = await e7s(sz); await chip()   # 내 일정 켬 → 재고 → 끔
    ok = (isinstance(a, list) and isinstance(c, list) and a[:2] == [True, 2] and c[:2] == [True, 2] and a[2] == c[2] and a[2] <= 50
          and a[3] <= 80 + a[4] * 50 and c[3] <= 80 + c[4] * 50)
    check('작은 달력: 칩·알약(두 칸)이 달력 머리줄 안, 칸 높이 내 일정 끔·켬 같고 ≤50px, 상자 ≤80+줄×50', ok, [a, c])
    # 360px: 가로 넘침 없음(달력·비교 둘 다), 버튼 줄이 넘치면 다음 줄 오른쪽
    await pg7.set_viewport_size({'width': 360, 'height': 800}); await pg7.wait_for_timeout(200)
    ov = """(()=>{const r=document.getElementById('srch-results'), two=document.querySelector('.mc-ctl'), hd=two&&two.closest('.mc-hd,.srch-list-hd');
      const t=two&&two.getBoundingClientRect(), h=hd&&hd.getBoundingClientRect();
      return [document.documentElement.scrollWidth<=360, document.body.scrollWidth<=360, r.scrollWidth<=r.clientWidth, !!t && t.right<=h.right+0.5 && t.left>=h.left-0.5 && t.right<=360]})()"""
    o1 = await e7s(ov); await chip(); o2 = await e7s(ov); await chip()
    check('작은 달력: 360px 가로 넘침 없음(내 일정 끔·켬), 칩+알약은 줄 안', o1 == [True, True, True, True] and o2 == [True, True, True, True], [o1, o2])
    await pg7.set_viewport_size({'width': 390, 'height': 844}); await pg7.wait_for_timeout(200)
    # 11/30 시안 B2: 숫자는 작품색 없이 요일색만·보통 굵기. 11/30 시안 E1: 이모지는 내 표가 칠해지는 회차만(회차마다 하나) — 표 없는 회차 날은 진한 숫자만, '달력'에선 회색 없음
    got = await e7s("""(()=>{const T=_myCalT; if(!T) return 'no _myCalT'; const bad=[]; const att=getAttended();
      const cells=[...document.querySelectorAll('.mycal .mc-day')];
      cells.forEach(c=>{const ds=c.dataset.ds, n=c.querySelector('.mc-n'); if(!n){bad.push('no .mc-n');return;}
        const ws=T.shown.filter(x=>x.s.date===ds&&hasLiveTicket((att[ds]||[]).filter(r=>recHit(r,x.w.id,x.s)))), ic=[...c.querySelectorAll('.mc-r i:not(.g)')];
        if(getComputedStyle(n).fontWeight!==(c.classList.contains('on')?'700':'400')) bad.push(ds+' w'+getComputedStyle(n).fontWeight); if(c.style.getPropertyValue('--c')) bad.push(ds+' --c');
        if(ic.length!==ws.length) bad.push(ds+' icons '+ic.length+'/'+ws.length); if(c.querySelector('.mc-r i.g')) bad.push(ds+' grey');});
      return [cells.some(c=>c.classList.contains('on')), bad.slice(0,4)]})()""")
    check('작은 달력: 달력 보기 = 숫자는 작품색 없이 굵기는 회차 날 600·없는 날 400(12/1), 이모지는 내 표 회차만(표 없는 회차 날은 숫자만), 회색 이모지 없음', got == [True, []], got)
    lg = await e7s("""(()=>[document.querySelectorAll('.mycal .mc-lg').length, !/날짜를 누르면/.test(document.querySelector('.mycal')?.textContent||'x 날짜를 누르면')])()""")
    await e7s(f"pickSearch('actor', {json.dumps(one)})")
    lg1 = await e7s("!!document.querySelector('.mycal') && !document.querySelector('.mycal .mc-lg')")
    check('작은 달력: 범례 없음(두 작품 배우도 — 카드 머리가 범례), 안내 문장 없음', lg == [0, True] and lg1 is True, [lg, lg1])
    # 작품 카드도 알약이 달력 머리줄 안(12/1 시안 C) — 지난 회차가 없는 작품도 같다
    wk = await e7s("""(()=>{const ws=catalog('all').works.filter(w=>rowsOf(w).some(s=>s.date>=todayStr));
      const np=ws.find(w=>!rowsOf(w).some(s=>s.date<todayStr)), wp=ws.find(w=>rowsOf(w).some(s=>s.date<todayStr)); return [np&&np.id, wp&&wp.id]})()""")
    wres = []
    for wid in (wk if isinstance(wk, list) else []):
        if not wid: wres.append(None); continue
        await e7s(f"pickSearch('work', {json.dumps(wid)})")
        wres.append(await e7s("""(()=>{const hd=document.querySelector('.mycal .mc-hd'), two=document.querySelector('.mc-seg');
          return [!!hd && !!two && hd.contains(two), !!document.querySelector('.mycal'), Math.round(document.querySelector('.mycal .mc-day')?.getBoundingClientRect().height||0)]})()"""))
    check('작은 달력: 작품 카드도 알약이 달력 머리줄 안(지난 회차 없는 작품 포함), 칸 높이 배우 카드와 같음', all(x is None or (x[:2] == [True, True] and isinstance(a, list) and x[2] == a[2]) for x in wres) and any(x for x in wres), [wk, wres, a])
    # 비교 — 내 기록·내 일정 꾸며 넣기: 회차 있는 날 A(배우 회차 예매 1 + 다른 작품 1 + 내 일정 1), 날 B(기록 4개)
    await e7s(f"pickSearch('actor', {json.dumps(multi)})")
    got = await e7s("""(()=>{const T=_myCalT, ym=_myCalYM; const days=[...new Set(T.shown.map(x=>x.s.date).filter(d=>d.startsWith(ym)&&d>=todayStr))].sort();
      const A=days[0], s=T.shown.filter(x=>x.s.date===A).sort((a,b)=>(a.s.time||'').localeCompare(b.s.time||''))[0];
      let B=null; for(let d=1;d<=28;d++){const ds=ym+'-'+String(d).padStart(2,'0'); if(ds!==A&&!T.shown.some(x=>x.s.date===ds)){B=ds;break;}}
      window._mA=A; window._mB=B; window._g7=getAttended; window._c7=getCustom;
      const other=catalog('all').works.find(w=>w.id!==s.w.id);
      getAttended=()=>{const a={..._g7()}; a[A]=[{appId:s.w.id,date:A,time:s.s.time||'',showId:s.s._showId||'',status:'예매'},{appId:other.id,date:A,time:'00:30'}];
        a[B]=['10:00','11:00','12:00','13:00'].map(t=>({appId:other.id,date:B,time:t})); return a;};
      getCustom=()=>_c7().concat([{id:987654,date:A,name:'송년회',time:'23:30',kind:'etc',icon:'🍽️'}]);
      renderSearch(); return [A,B,s.w.icon,other.icon]})()""")
    pre = await e7s("""(()=>{const c=document.querySelector(`.mycal .mc-day[data-ds="${_mA}"]`); return c ? c.querySelector('.mc-n').getBoundingClientRect().top - c.getBoundingClientRect().top : null})()""")
    await chip()   # 내 일정 켬
    # 11/30 시안 E1: 칸 이모지 = 전부 내 것(컬러) — 3개면 작게, 넷부터 앞 둘 + '+N'. 카드 회차 예매는 그 작품 이모지 하나(점 없음)
    # 날 A: 카드 작품 예매 1 + 다른 작품 기록 00:30 + 송년회 = 3 / 날 B: 카드 회차 없음 + 내 기록 4 → 2 + '+2'. 칸 높이는 한 줄(30px)
    got2 = await e7s("""(()=>{const cell=ds=>document.querySelector(`.mycal .mc-day[data-ds="${ds}"]`); const a=cell(_mA), b=cell(_mB);
      const top=c=>c.querySelector('.mc-n').getBoundingClientRect().top - c.getBoundingClientRect().top;
      const plain=[...document.querySelectorAll('.mycal .mc-day')].find(c=>!c.querySelector('.mc-r i'));
      return [a && a.querySelectorAll('.mc-r i:not(.g)').length, a && a.querySelectorAll('.mc-r i.g').length, document.querySelectorAll('.mycal .mc-grid u').length,
        b && b.querySelectorAll('.mc-r i:not(.g)').length, b && (b.querySelector('.mc-r small')||{}).textContent,
        a && plain ? Math.abs(top(a)-top(plain))<0.5 : 'no cell', a && b ? Math.abs(top(a)-top(b))<0.5 : 'no cell', getComputedStyle(a).height]})()""")
    check('작은 달력: + 내 일정 = 내 것 이모지 컬러(카드 회차 예매·다른 기록·내 일정, 점 없음, 넷부터 2개 + +N), 숫자 높이 안 바뀜, 칸 30px', got2 == [3, 0, 0, 2, '+2', True, True, '30px'], [got, got2, pre])
    # 날짜 고르기 — 달력 상자 안 그날 상자: 비교 중엔 내 일정 줄 먼저 → 실선 → 이 카드 회차 줄(시각 순, 11/30 안 B — 묶음 이름 없음). 아래 목록은 그대로
    got3 = await e7s("""(()=>{const c=document.querySelector(`.mycal .mc-day[data-ds="${_mA}"]`); c.click();
      const box=document.querySelector('.mycal .mg-day'), sel=document.querySelector('.mycal .mc-day.sel');
      const d=new Date(_mA+'T00:00:00'), want=_mA.slice(5).replace('-','/')+'('+DOW[d.getDay()]+')';
      const mine=box?[...box.querySelectorAll('.mg-row.mine')]:[], times=mine.map(r=>r.querySelector('.mg-t')?.textContent.trim());
      const n=_myCalT.shown.filter(x=>x.s.date===_mA).length, st=box?[...box.querySelectorAll('.mg-row:not(.mine)')].map(r=>r.querySelector('.mg-t').textContent.trim()):[];
      return [!!sel && sel.dataset.ds===_mA, !!box && box.querySelector('.mg-hd').textContent.includes(want), """ + NOLIST + """===0,
        !!box && !!box.querySelector('.mg-cut') && !box.querySelector('.mg-lbl'), mine.length, times.join(',')===[...times].sort().join(','), mine.some(r=>r.textContent.includes('송년회')),
        st.length===n && st.join(',')===[...st].sort().join(','), times.join(','),
        !!box && [...box.querySelectorAll('.mg-row,.mg-cut')].map(x=>x.classList.contains('mg-cut')?'C':x.classList.contains('mine')?'M':'S').join('').replace(/S+/,'S').replace(/M+/,'M')]})()""")
    # 11/30: 이 카드 작품 예매 회차는 회차 줄에만 — 내 일정 줄엔 다른 작품 기록(00:30)·송년회(23:30) 둘
    check('작은 달력: 날짜 누르면 달력 안 그날 상자(머리·회차 줄 시각 순 → 실선 → 내 일정 2개 시각 순(12/1 순서) — 카드 회차 예매는 빠짐·묶음 이름 없음), 달력 모드라 목록 줄 없음', got3 == [True, True, True, True, 2, True, True, True, '00:30,23:30', 'SCM'], got3)
    got4 = await e7s("""(()=>{document.querySelector('.mycal .mg-hd .mg-x').click(); const a=[!document.querySelector('.mg-day'), !document.querySelector('.mycal .mc-day.sel'), _myCalSel===null];
      document.querySelector(`.mycal .mc-day[data-ds="${_mA}"]`).click(); document.querySelector(`.mycal .mc-day[data-ds="${_mA}"]`).click(); a.push(!document.querySelector('.mg-day'));
      document.querySelector(`.mycal .mc-day[data-ds="${_mA}"]`).click(); document.querySelector('.mc-mine').click();
      a.push(!!document.querySelector('.mg-day') && !document.querySelector('.mg-cut') && !document.querySelector('.mg-row.mine') && document.querySelectorAll('.mg-day .mg-row').length>0);
      return a})()""")
    check('작은 달력: ✕·다시 누르면 해제, 내 일정 칩 끄면 그날 상자에 회차 줄만(실선 없음)', got4 == [True, True, True, True, True], got4)
    await e7s("getAttended=_g7; getCustom=_c7; localStorage.removeItem(MYCAL_KEY); localStorage.removeItem(MYMINE_KEY); closeSearch()")
    check('페이지 오류 없음 (작은 달력 11/29)', not errs7, '; '.join(errs7)[:200])
    await pg7.close()



async def mcal1130(b):
    # 11/30 사용자: 날짜 고르면 목록을 거르던 것(a08f095)을 예전 구조로 — 그날 상자는 달력 상자 안, 아래 전체 목록은 그대로(B 두 줄), 굵기 줄임(G-light)
    pg8, errs8 = await page(b)
    e8 = pg8.evaluate
    async def e8s(js):
        try: return await e8(js)
        except Exception as ex: return 'ERR ' + str(ex).splitlines()[0][:160]
    await e8("localStorage.setItem(MYCAL_KEY,'cmp'); localStorage.setItem(MYMINE_KEY,'1')")
    await e8("openSearch()"); await settle(pg8, 1500)
    who = await e8s("""async()=>{await ensureCatalog(); const acts=new Map(); catalog('all').works.forEach(w=>rowsOf(w).forEach(s=>{if(s.date<todayStr)return; getActorFields(s).forEach(k=>{const n=s[k]; if(!n)return; if(!acts.has(n))acts.set(n,new Set()); acts.get(n).add(w.id)})}));
      const m=[...acts.entries()].find(([n,ws])=>ws.size>1); return m&&m[0]}""")
    await e8s(f"pickSearch('actor', {json.dumps(who)})")
    # 그날 상자에 들어갈 내 일정: 회차 있는 첫 날 A 에 내 일정 하나
    A = await e8s("""(()=>{const T=_myCalT, ym=_myCalYM; const A=[...new Set(T.shown.map(x=>x.s.date).filter(d=>d.startsWith(ym)&&d>=todayStr))].sort()[0];
      window._g8=getCustom; getCustom=()=>_g8().concat([{id:987655,date:A,name:'저녁 약속',time:'21:30',kind:'etc',icon:'🍽️'}]); renderSearch(); return A})()""")
    n0 = await e8s(NOLIST)
    await e8s(f"document.querySelector(`.mycal .mc-day[data-ds=\"{A}\"]`).click()")
    st = await e8s(f"""(()=>{{const box=document.querySelector('.mycal .mg-day'); const ws=[...new Set(_myCalT.shown.filter(x=>x.s.date==='{A}').map(x=>x.w.id))];
      const n=_myCalT.shown.filter(x=>x.s.date==='{A}').length, rows=box?[...box.querySelectorAll('.mg-row:not(.mine)')]:[];
      return [""" + NOLIST + f""", !!box, !!box&&!!box.querySelector('.mg-row.mine')&&!!box.querySelector('.mg-cut'), rows.length, n,
        ws.length>0 && rows.every(r=>ws.includes(r.dataset.w) && (r.querySelector('.mg-n')||{{}}).textContent.trim().length>2)]}})()""")
    # 12/1: 달력 모드(달력·+ 내 일정)엔 아래 목록이 없다 — 날짜를 눌러도 .mycal 밖엔 목록 줄·지난 회차·묶음 머리·이벤트 행 없음
    check('그날 상자: 달력 모드엔 .mycal 밖에 목록 줄·지난 회차·묶음 머리·이벤트 행 없음(날짜 눌러도)', isinstance(st, list) and n0 == 0 and st[0] == 0, [n0, st])
    check('그날 상자: 비교 중엔 달력 상자 안에 있고 내 일정 줄·실선 있음', isinstance(st, list) and st[1] and st[2], st)
    check('그날 상자: 회차 줄 = 그날 회차 수, 줄마다 작품 아이콘·이름(배우 카드)', isinstance(st, list) and st[3] == st[4] and st[4] > 0 and st[5], st)
    await e8s("document.querySelector('.mc-mine').click()")   # 내 일정 칩 끔(달력 그대로)
    cal = await e8s("(()=>{const box=document.querySelector('.mycal .mg-day'); return [!!box, !!box&&!box.querySelector('.mg-cut')&&!box.querySelector('.mg-row.mine'), box?box.querySelectorAll('.mg-row').length:0]})()")
    check('그날 상자: 달력만 볼 땐 내 일정 줄·실선 없이 회차 줄만', cal == [True, True, st[3] if isinstance(st, list) else -1], cal)
    await e8s("document.querySelector('.mc-mine').click()")   # 다시 켬
    x = await e8s("(()=>{const b=document.querySelector('.mycal .mg-hd .mg-x'); if(!b) return 'no ✕'; b.click(); return [_myCalSel, !document.querySelector('.mg-day'), !document.querySelector('.mycal .mc-day.sel')]})()")
    check('그날 상자: ✕ 누르면 고른 날 풀림', x == [None, True, True], x)
    # 목록에서 보기(12/1) — 달력 모드엔 목록이 없어서 목록 모드로 바꾼 뒤(고른 날 풀림) 그날 첫 줄로 스크롤·깜빡. 앞날은 목록 중간쯤 날로
    jump = """(ds=>{localStorage.setItem(MYCAL_KEY,'cmp'); localStorage.setItem(MYMINE_KEY,'1'); _myCalYM=ds.slice(0,7); _myCalSel=ds; renderSearch(); scrollTo(0,0);
      const go=document.querySelector('.mycal .mg-go'); if(!go) return 'no go'; go.click(); return 'ok'})"""
    seen = """(ds=>{const el=document.querySelector(`.srch-sess > .srch-row[data-ds="${ds}"]`); const r=el&&el.getBoundingClientRect();
      return [myCalMode(), !document.querySelector('.mycal'), _myCalSel, !!el, !!el&&el.classList.contains('flash'), !!r&&r.top>=0&&r.bottom<=innerHeight]})"""
    far = await e8s("""(()=>{const ds=[...new Set(_myCalT.shown.map(x=>x.s.date).filter(d=>d>=todayStr))].sort(); return ds[Math.min(ds.length-1, 12)]})()""")
    j1 = await e8s(f"{jump}({json.dumps(far)})"); await pg8.wait_for_timeout(900)
    jp = await e8s(f"{seen}({json.dumps(far)})")
    check('그날 상자: 목록에서 보기 → 목록 모드로 바뀌고(고른 날 풀림) 그날 첫 줄로 스크롤·깜빡', j1 == 'ok' and jp == ['', True, None, True, True, True], [far, j1, jp])
    # 지난 날이면 접힌 지난 회차를 그날까지 펼친 뒤 찾는다
    past = await e8s("""(()=>{const ds=[...new Set(_myCalT.shown.map(x=>x.s.date).filter(d=>d<todayStr))].sort(); return ds[0]||null})()""")
    if past:
        await e8s("_srchPastOpen=0")
        j2 = await e8s(f"{jump}({json.dumps(past)})"); await pg8.wait_for_timeout(900)
        jp2 = await e8s(f"{seen}({json.dumps(past)})")
        check('그날 상자: 목록에서 보기(지난 날) → 목록 모드, 지난 회차 펼쳐 그날 줄 깜빡', j2 == 'ok' and jp2 == ['', True, None, True, True, True], [past, j2, jp2])
    else:
        check('그날 상자: 목록에서 보기(지난 날) → 목록 모드, 지난 회차 펼쳐 그날 줄 깜빡', True, 'skip: 지난 회차 없음')
    await e8s("localStorage.setItem(MYCAL_KEY,'cmp'); localStorage.setItem(MYMINE_KEY,'1')")
    # 360px 가로 넘침 없음(고른 날 상자 포함)
    await e8s(f"_myCalYM='{A[:7]}'; _myCalSel='{A}'; renderSearch()")
    await pg8.set_viewport_size({'width': 360, 'height': 800}); await pg8.wait_for_timeout(200)
    ov = await e8s("(()=>{const r=document.getElementById('srch-results'); return [!!document.querySelector('.mg-day'), document.documentElement.scrollWidth<=360, r.scrollWidth<=r.clientWidth]})()")
    check('그날 상자: 360px 가로 넘침 없음', ov == [True, True, True], ov)
    await pg8.set_viewport_size({'width': 390, 'height': 844}); await pg8.wait_for_timeout(200)
    # 굵기 줄임 — 목록·그날 상자의 시각은 400 (토·일 색은 그대로), 목록에 🎫 없음
    wt = await e8s("""(()=>{const b=[...document.querySelectorAll('.mg-day .mg-t')]; const bw=b.length>0 && b.every(e=>getComputedStyle(e).fontWeight==='400');
      setMyCal(''); const t=[...document.querySelectorAll('.srch-sess > .srch-row')].map(r=>r.querySelector('.ml-t'));   // 목록 줄은 목록 모드에서(12/1)
      const r=[t.length>0 && t.every(e=>e && getComputedStyle(e).fontWeight==='400'), bw,
        ![...document.querySelectorAll('.srch-sess > .srch-row')].some(r=>r.textContent.includes('🎫'))]; return r})()""")
    check('목록·그날 상자 시각 굵지 않음(400), 목록에 🎫 없음', wt == [True, True, True], wt)
    await e8s("getCustom=_g8; localStorage.removeItem(MYCAL_KEY); localStorage.removeItem(MYMINE_KEY); closeSearch()")
    check('페이지 오류 없음 (그날 상자 11/30)', not errs8, '; '.join(errs8)[:200])
    await pg8.close()


# 11/30 사용자: 예매한 회차가 '내 일정'과 작품 묶음에 두 번 나와 헷갈림 → 회차 줄로 있는 회차 기록은 내 일정 줄에서 뺀다.
# 남는 게 없으면 내 일정 줄·실선(.mg-cut) 없음('없음'도 안 씀). (11/30 안 B 부터 묶음 이름 대신 실선으로 검사)
async def mcalDedup1130(b):
    pg9, errs9 = await page(b)
    e9 = pg9.evaluate
    async def e9s(js):
        try: return await e9(js)
        except Exception as ex: return 'ERR ' + str(ex).splitlines()[0][:160]
    await e9("localStorage.setItem(MYCAL_KEY,'cmp'); localStorage.setItem(MYMINE_KEY,'1')")
    await e9("openSearch()"); await settle(pg9, 1500)
    who = await e9s("""async()=>{await ensureCatalog(); const acts=new Map(); catalog('all').works.forEach(w=>rowsOf(w).forEach(s=>{if(s.date<todayStr)return; getActorFields(s).forEach(k=>{const n=s[k]; if(!n)return; acts.set(n,(acts.get(n)||0)+1)})}));
      const m=[...acts.entries()].find(([n,c])=>c>=4); return m&&m[0]}""")
    await e9s(f"pickSearch('actor', {json.dumps(who)})")
    # 회차 있는 날 A(카드 회차 예매 + 내 일정 🎤), 날 C(카드 회차 예매만)
    seed = await e9s("""(()=>{const T=_myCalT; const days=[...new Set(T.shown.map(x=>x.s.date).filter(d=>d>=todayStr))].sort();
      const A=days[0], C=days[1]; const first=d=>T.shown.filter(x=>x.s.date===d).sort((a,b)=>(a.s.time||'').localeCompare(b.s.time||''))[0];
      const sa=first(A), sc=first(C); window._g9=getAttended; window._c9=getCustom;
      const rec=(x,d)=>({appId:x.w.id,date:d,time:x.s.time||'',showId:x.s._showId||'',status:'예매'});
      getAttended=()=>{const a={..._g9()}; a[A]=[rec(sa,A)]; a[C]=[rec(sc,C)]; return a;};
      getCustom=()=>_c9().filter(e=>!customOn([e],A).length&&!customOn([e],C).length).concat([{id:987656,date:A,name:'H.WINTER',time:'23:50',kind:'show',icon:'🎤'}]);
      window._dA=A; window._dC=C; _myCalYM=A.slice(0,7); renderSearch(); return [A,C,sa.w.id,sa.s.time,sc.w.id,sc.s.time]})()""")
    box = """(ds=>{_myCalYM=ds.slice(0,7); _myCalSel=ds; renderSearch(); const box=document.querySelector('.mycal .mg-day'); if(!box) return 'no box';
      const mine=[...box.querySelectorAll('.mg-row.mine')];
      return {lbl:!!box.querySelector('.mg-cut'), none:!!box.querySelector('.mg-none'), mine:mine.map(r=>r.querySelector('.mg-t').textContent.trim()+' '+r.querySelector('.mg-n').textContent.trim()),
        work:[...box.querySelectorAll('.mg-row:not(.mine)')].map(r=>[r.dataset.w, r.querySelector('.mg-t').textContent.trim(), (r.querySelector('.ml-mark.book')||{}).textContent||''])}})"""
    ra = await e9s(f"{box}(_dA)")
    rc = await e9s(f"{box}(_dC)")
    ok_a = isinstance(ra, dict) and isinstance(seed, list) and ra['lbl'] and ra['mine'] == ['23:50 🎤H.WINTER']         and [seed[2], seed[3], '예매'] in ra['work']
    check("그날 상자: 회차 줄에 있는 예매 회차는 내 일정 줄에 안 나옴(회차 줄에 ● 예매), 내 일정 🎤 은 남음(실선 있음)", ok_a, [seed, ra])
    ok_c = isinstance(rc, dict) and isinstance(seed, list) and not rc['lbl'] and not rc['none'] and rc['mine'] == []         and [seed[4], seed[5], '예매'] in rc['work']
    check("그날 상자: 내 것이 카드 회차 예매뿐인 날은 내 일정 줄·실선 없음('없음'도 없음)", ok_c, [seed, rc])
    await e9s("getAttended=_g9; getCustom=_c9; localStorage.removeItem(MYCAL_KEY); localStorage.removeItem(MYMINE_KEY); closeSearch()")
    check('페이지 오류 없음 (그날 상자 중복 빼기 11/30)', not errs9, '; '.join(errs9)[:200])
    await pg9.close()


# 11/30 그날 상자 디자이너 안 B: 묶음 이름 없음, 회차 줄 → 점선(12/5 실선→점선) → 내 일정 줄.
# 12/5: 줄 바탕은 어디도 칠하지 않는다(예전 내 표 줄 회색 바탕 없앰) — 내 표는 ● 예매 / ○ 미정 표시로만. 옛 양도 예정(selling)은 미정
async def mcalShade1130(b):
    pg, errs = await page(b)
    e = pg.evaluate
    async def es(js):
        try: return await e(js)
        except Exception as ex: return 'ERR ' + str(ex).splitlines()[0][:160]
    await e("localStorage.setItem(MYCAL_KEY,'cmp'); localStorage.setItem(MYMINE_KEY,'1')")
    await e("openSearch()"); await settle(pg, 1500)
    # 앞으로 한 날에 회차가 둘 이상인 날이 가장 많은 배우
    who = await es("""async()=>{await ensureCatalog(); const m=new Map(); catalog('all').works.forEach(w=>rowsOf(w).forEach(s=>{if(s.date<todayStr)return; getActorFields(s).forEach(k=>{const n=s[k]; if(!n)return; const key=n+'|'+s.date; m.set(key,(m.get(key)||0)+1)})}));
      const two=[...m.entries()].filter(([k,c])=>c>=2).map(([k])=>k.split('|')[0]); const cnt=n=>two.filter(x=>x===n).length;
      return two.sort((a,b)=>cnt(b)-cnt(a))[0]||null}""")
    await es(f"pickSearch('actor', {json.dumps(who)})")
    # 날 A: 회차1 예매 · 회차2 미정 · 다른 작품 예매(00:30) · 🎤 공연 내 일정 · 🎙 공연 내 일정 미정 · 📌 기타
    # 날 C: 회차 양도 / 날 D: 회차 옛 양도 예정(selling → 미정) / _sh.both: 날 A 회차 둘 다 예매(붙은 줄)
    seed = await es("""(()=>{const T=_myCalT; const by={}; T.shown.forEach(x=>{if(x.s.date>=todayStr)(by[x.s.date]=by[x.s.date]||[]).push(x)});
      const days=Object.keys(by).sort(); const A=days.find(d=>by[d].length>=2); const rest=days.filter(d=>d!==A); const C=rest[0], D=rest[1];
      const srt=d=>by[d].sort((a,b)=>(a.s.time||'').localeCompare(b.s.time||'')); const [a1,a2]=srt(A), c1=srt(C)[0], d1=srt(D)[0];
      const other=catalog('all').works.find(w=>!T.shown.some(x=>x.w.id===w.id));
      const rec=(x,d,o)=>({appId:x.w.id,date:d,time:x.s.time||'',showId:x.s._showId||'',status:'예매',...o});
      window._gS=getAttended; window._cS=getCustom; window._sh={A,C,D,a1:a1.s.time||'',a2:a2.s.time||'',other:other.id,both:false};
      getAttended=()=>{const a={..._gS()}; a[A]=_sh.both?[rec(a1,A),rec(a2,A)]:[rec(a1,A),rec(a2,A,{tentative:true}),{appId:other.id,date:A,time:'00:30',status:'예매'}];
        a[C]=[rec(c1,C,{transferred:true})]; a[D]=[rec(d1,D,{tentative:true})]; return a;};
      getCustom=()=>_cS().filter(e=>![A,C,D].some(d=>customOn([e],d).length)).concat(_sh.both?[]:[
        {id:987661,date:A,name:'H.WINTER',time:'23:50',kind:'show',icon:'🎤'},{id:987662,date:A,name:'K.SPRING',time:'23:40',kind:'show',icon:'🎙️',tentative:true},
        {id:987663,date:A,name:'병원',time:'23:30',kind:'etc',icon:'📌'}]);
      _myCalYM=A.slice(0,7); renderSearch(); return [A,C,D,a1.w.id,_sh.a1,_sh.a2,other.id]})()""")
    box = """(ds=>{_myCalYM=ds.slice(0,7); _myCalSel=ds; renderSearch(); const box=document.querySelector('.mycal .mg-day'); if(!box) return 'no box';
      const kids=[...box.children].filter(x=>x.matches('.mg-row,.mg-cut')).map(x=>x.classList.contains('mg-cut')?'CUT':x.classList.contains('mine')?'M':'S');
      const sh=r=>{const c=getComputedStyle(r).backgroundColor; return c!=='rgba(0, 0, 0, 0)'&&c!=='transparent'};
      const rows=[...box.querySelectorAll('.mg-row')].map(r=>({t:r.querySelector('.mg-t').textContent.trim(), mine:r.classList.contains('mine'), n:(r.querySelector('.mg-n')||{}).textContent||'',
        sh:sh(r), mark:[...r.querySelectorAll('.ml-mark')].map(m=>m.textContent.trim()).join(',')}));
      return {lbl:box.querySelectorAll('.mg-lbl').length, cut:box.querySelectorAll('.mg-cut').length, order:kids.join(''), rows}})"""
    ra = await es(f"{box}(_sh.A)")
    ok = isinstance(ra, dict)
    def row(r, t, mine=None):
        return next((x for x in (r['rows'] if isinstance(r, dict) else []) if x['t'] == t and (mine is None or x['mine'] == mine)), None)
    check('그날 상자 B: 묶음 이름(.mg-lbl) 없음', ok and ra['lbl'] == 0, ra)
    check('그날 상자 B: 이 카드 회차 줄 → 점선(.mg-cut) 하나 → 내 일정 줄(12/1 순서)', ok and ra['cut'] == 1 and re.fullmatch(r'S+CUTM+', ra['order']) is not None, ra.get('order') if ok else ra)
    sd = seed if isinstance(seed, list) else [''] * 7
    a1, a2, oth = row(ra, sd[4], False), row(ra, sd[5], False), row(ra, '00:30', True)
    win, spr, pin = row(ra, '23:50', True), row(ra, '23:40', True), row(ra, '23:30', True)
    got = [x and x['sh'] for x in (a1, a2, oth, win, spr, pin)]
    check('그날 상자 바탕 없음(12/5): 예매·미정·공연 내 일정·기타 어느 줄도 칠하지 않음', got == [False, False, False, False, False, False], [seed, got, ra])
    mk = [x and x['mark'] for x in (a1, a2, oth, win, spr, pin)]
    check("그날 상자 표시: 예매 줄 '예매'·미정 '미정'·공연 내 일정 '예매'/'미정'·기타 표시 없음", mk == ['예매', '미정', '예매', '예매', '미정', ''], mk)
    rc = await es(f"{box}(_sh.C)"); rd = await es(f"{box}(_sh.D)")
    check("그날 상자: 양도·미정 줄도 바탕 없음, 미정 줄 '미정' 표시, 내 일정 없으면 점선 없음",
          isinstance(rc, dict) and isinstance(rd, dict) and not any(x['sh'] for x in rc['rows'] + rd['rows']) and any(x['mark'] == '미정' for x in rd['rows']) and rc['cut'] == 0 and rd['cut'] == 0, [rc, rd])
    check('그날 상자 B: 배우 카드 회차 줄에 작품 아이콘·이름', ok and all(len(x['n'].strip()) > 2 for x in ra['rows'] if not x['mine']), ra)
    # 12/5 줄 모양: 바탕·둥근 모서리·음수 여백 없음, 시각 글자 제자리, 점선(.mg-cut) dashed. 붙은 예매 줄 둘도 바탕 없음
    geo = await es("""(()=>{_myCalSel=_sh.A; renderSearch(); const box=document.querySelector('.mycal .mg-day');
      const rows=[...box.querySelectorAll('.mg-row')], cs=r=>getComputedStyle(r), cut=box.querySelector('.mg-cut');
      const tx=r=>Math.round(r.querySelector('.mg-t').getBoundingClientRect().left);
      return [rows.length>0 && rows.every(r=>cs(r).backgroundColor==='rgba(0, 0, 0, 0)' && cs(r).borderTopLeftRadius==='0px' && cs(r).marginLeft==='0px'),
        new Set(rows.map(tx)).size===1, !!cut && cs(cut).borderTopStyle==='dashed', !box.querySelector('.sh-book')]})()""")
    await es("_sh.both=true")
    gap = await es("""(()=>{_myCalSel=_sh.A; renderSearch(); const r=[...document.querySelectorAll('.mycal .mg-day .mg-row')];
      return r.length>=2 && r.every(x=>getComputedStyle(x).backgroundColor==='rgba(0, 0, 0, 0)')})()""")
    await es("_sh.both=false; renderSearch()")
    check('그날 상자 줄 모양(12/5): 바탕·둥근 모서리·음수 여백 없음·시각 제자리, .mg-cut 점선, 붙은 예매 줄도 바탕 없음', geo == [True, True, True, True] and gap is True, [geo, gap])
    # 목록은 칠하지 않음 — 예매 줄 바탕 = 표 없는 줄 바탕. 목록은 목록 모드에서만 나와서(12/1) 바꿔 보고 + 내 일정으로 돌린다
    lst = await es("""(()=>{setMyCal(''); const rows=[...document.querySelectorAll('.srch-sess > .srch-row')];
      const bg=r=>getComputedStyle(r).backgroundColor, bk=rows.filter(r=>r.querySelector('.ml-mark.book')), pl=rows.filter(r=>!r.querySelector('.ml-mark'));
      const r=[bk.length>0, pl.length>0, bk.every(r=>bg(r)===bg(pl[0])), !rows.some(r=>r.classList.contains('sh-book'))];
      localStorage.setItem(MYCAL_KEY,'cmp'); localStorage.setItem(MYMINE_KEY,'1'); _myCalSel=_sh.A; renderSearch(); return r})()""")
    check('목록 모드 목록 줄은 음영 없음(예매 줄 바탕 = 표 없는 줄)', lst == [True, True, True, True], lst)
    # 달력만 볼 땐 내 일정 줄·실선 없음
    await es("document.querySelector('.mc-mine').click()")   # 내 일정 칩 끔
    cal = await es("(()=>{const b=document.querySelector('.mycal .mg-day'); return b?[b.querySelectorAll('.mg-row.mine').length, b.querySelectorAll('.mg-cut').length, b.querySelectorAll('.mg-lbl').length, b.querySelectorAll('.mg-row').length>0]:'no box'})()")
    check('그날 상자 B: 달력만 볼 땐 내 일정 줄·실선·묶음 이름 없음', cal == [0, 0, 0, True], cal)
    await es("document.querySelector('.mc-mine').click()")   # 내 일정 칩 켬
    # 작품 카드 — 회차 줄은 아이콘만(이름 없음)
    wid = json.dumps(sd[3])
    wk = await es(f"""(()=>{{pickSearch('work', {wid}); _myCalYM=_sh.A.slice(0,7); _myCalSel=_sh.A; renderSearch();
      const w=catalog('all').works.find(x=>x.id==={wid}), rows=[...document.querySelectorAll('.mycal .mg-day .mg-row:not(.mine)')];
      return [rows.length>0, rows.every(r=>{{const n=r.querySelector('.mg-n'); return !!n && n.textContent.trim()===(w.icon||'').trim()}}), document.querySelectorAll('.mycal .mg-lbl').length]}})()""")
    check('그날 상자 B: 작품 카드 회차 줄은 아이콘만(이름 없음)', wk == [True, True, 0], wk)
    await es(f"pickSearch('actor', {json.dumps(who)})")
    # 360px: 가로 넘침 없음, 캐스팅 이름 중간에서 안 꺾임 — 이름마다 줄 상자 하나(그날 상자·아래 목록)
    await pg.set_viewport_size({'width': 360, 'height': 800}); await pg.wait_for_timeout(200)
    nw = await es("""(()=>{_myCalYM=_sh.A.slice(0,7); _myCalSel=_sh.A; renderSearch(); const r=document.getElementById('srch-results'), box=document.querySelector('.mycal .mg-day');
      const cal=document.querySelector('.srch-card'), cn=[...document.querySelectorAll('.mycal .mg-day .cn, .srch-sess > .srch-row .cn')], bad=cn.filter(x=>x.getClientRects().length!==1).map(x=>x.textContent);
      return [!!box, cn.length>0, bad.slice(0,3), document.documentElement.scrollWidth<=360, r.scrollWidth<=r.clientWidth, cal?cal.scrollWidth<=cal.clientWidth:false]})()""")
    check('360px: 캐스팅 이름 중간에서 안 꺾임(그날 상자·목록, 이름마다 .cn 줄 상자 하나), 가로 넘침 없음(문서·찾기 결과·카드)', nw == [True, True, [], True, True, True], nw)
    await pg.set_viewport_size({'width': 390, 'height': 844})
    await es("getAttended=_gS; getCustom=_cS; localStorage.removeItem(MYCAL_KEY); localStorage.removeItem(MYMINE_KEY); closeSearch()")
    check('페이지 오류 없음 (그날 상자 B·음영 11/30)', not errs, '; '.join(errs)[:200])
    await pg.close()


# 11/30 회차 상세 창 '내 기록' 표 줄 — 표가 있으면 캐스팅 아래·이벤트 위에 날짜 창과 같은 표 줄(좌석·상태·표 메모, 한 장에 한 줄),
# 줄을 누르면 그 표 수정 창. 아래 버튼은 늘 새 표 '+ 예매 기록' / 지난 회차 '+ 관람 기록'(12/6 B4 — 예전 '수정'은 첫 장만 열려 둘째 표 길이 없었다). 작품 카드·배우 카드 둘 다
async def sheetrec1130(b):
    pg, errs = await page(b)
    ev = pg.evaluate
    async def evs(js):
        try: return await ev(js)
        except Exception as ex: return 'ERR ' + str(ex).splitlines()[0][:160]
    await ev("localStorage.clear()"); await pg.reload(); await settle(pg, 2500)
    await ev("localStorage.setItem(HUB_NS+'apps', JSON.stringify([{id:'show_hatshepsut2026',name:'하트셉수트',icon:'🌙',color:'#d08a2e',kind:'data',scheduleUrl:SITE+'/shows/hatshepsut2026.json',appUrl:'',recordsKey:HUB_NS+'rec_hatshepsut2026'}]))")
    await ev("""localStorage.setItem(HUB_NS+'rec_hatshepsut2026',JSON.stringify([
        {id:'h1',date:'2026-12-26',time:'15:00',show:'하트셉수트',seatZone:'B',seatNumber:1,price:77000,status:'',memo:'표 메모 하나'},
        {id:'h2',date:'2026-12-27',time:'14:00',show:'하트셉수트',seatZone:'A',seatNumber:8,status:''},
        {id:'h3',date:'2026-12-27',time:'14:00',show:'하트셉수트',seatZone:'A',seatNumber:9,status:'양도',transferTo:'친구'}]))""")
    await pg.reload(); await settle(pg, 5000)
    W = 'show_hatshepsut2026'
    # 시트 읽기 — 표 줄, 아래 버튼, 자리(캐스팅 < 내 기록 < 이벤트)
    st = """(()=>{const b=document.getElementById('ev-sheet-body'); const kids=[...b.children];
      const rows=[...b.querySelectorAll('.tk-row')];
      const iRec=kids.findIndex(k=>k.querySelector('.tk-row')), iCast=kids.findIndex(k=>k.classList.contains('ev-cast')), iEv=kids.findIndex(k=>k.classList.contains('ev-item'));
      return {rows:rows.map(r=>[r.querySelector('.tk-st').textContent.trim(), r.querySelector('.tk-seat').textContent.trim(), r.querySelector('.tk-price').textContent.trim(), (r.querySelector('.tk-memo')||{}).textContent||'']),
        btns:[...b.querySelectorAll('.ev-foot .ev-btn')].map(x=>x.textContent.trim()), order:[iCast,iRec,iEv]}})()"""
    # n 번째 표 줄 / 글자가 sel 인 아래 버튼을 누른다
    tap = """(sel=>{const el=typeof sel==='number'?document.querySelectorAll('#ev-sheet-body .tk-row')[sel]:[...document.querySelectorAll('#ev-sheet-body .ev-foot .ev-btn')].find(x=>x.textContent.trim()===sel);
      if(!el) return 'no el'; el.click(); return 'ok'})"""
    # 열린 수정 창의 표 [열림, 표 id, 회차 창 열림]
    after = "(()=>{const o=document.getElementById('ov-extra-rec').classList.contains('open'); const r=[o, o&&_xr?_xr.rid:null, document.getElementById('ov-ev').classList.contains('open')]; closeExtraRec(); return r})()"
    async def open_from(card, ds, time):
        await evs("closeOverlays(); showSearch()"); await pg.wait_for_timeout(300)
        await evs(f"_srchPastOpen=100; pickSearch({json.dumps(card[0])}, {json.dumps(card[1])})"); await pg.wait_for_timeout(500)
        return await evs(f"""(()=>{{const r=[...document.querySelectorAll('.srch-row.ml-b')].find(x=>(x.getAttribute('onclick')||'').includes("'{W}','{ds}','{time}'"));
          if(!r) return 'no row'; r.click(); return document.getElementById('ov-ev').classList.contains('open')?'ok':'not open'}})()""")
    async def tap_and_read(ds, time, card, sel):
        o = await open_from(card, ds, time)
        if o != 'ok': return o
        t = await evs(f"{tap}({json.dumps(sel)})"); await pg.wait_for_timeout(500)
        return await evs(after) if t == 'ok' else t
    # 두 회차에 다 나오는 배우 — 배우 카드에서도 두 회차를 연다
    actor = await evs(f"""(()=>{{const w=catalog('all').works.find(x=>x.id==='{W}'); const s=rowsOf(w).find(x=>x.date==='2026-12-26'&&x.time==='15:00');
      const s2=rowsOf(w).find(x=>x.date==='2026-12-27'&&x.time==='14:00'); const ks=getActorFields(s).filter(k=>s[k]&&getActorFields(s2).some(j=>s2[j]===s[k]));
      return ks.length?s[ks[0]]:null}})()""")
    for card, nm in ((('work', W), '작품 카드'), (('actor', actor), '배우 카드')):
        o = await open_from(card, '2026-12-26', '15:00')
        s1 = await evs(st) if o == 'ok' else o
        ok1 = isinstance(s1, dict) and s1['rows'] == [['예매', 'B열 1번', '', '표 메모 하나']] and '+ 예매 기록' in s1['btns'] and '수정' not in s1['btns'] and '내 기록 보기' not in s1['btns'] \
            and s1['order'][0] >= 0 and s1['order'][1] > s1['order'][0] and (s1['order'][2] < 0 or s1['order'][2] > s1['order'][1])
        check(f"회차 창 내 기록({nm}): 표 한 장 — 캐스팅 아래 표 줄(상태·좌석·표 메모), 아래 버튼 '+ 예매 기록'", ok1, [actor, s1])
        r_row = await tap_and_read('2026-12-26', '15:00', card, 0)
        r_btn = await tap_and_read('2026-12-26', '15:00', card, '+ 예매 기록')
        check(f"회차 창 내 기록({nm}): 한 장 — 표 줄은 그 표 수정 창, '+ 예매 기록'은 새 표(rid 없음)", r_row == [True, 'h1', False] and r_btn == [True, None, False], [r_row, r_btn])
        o = await open_from(card, '2026-12-27', '14:00')
        s2 = await evs(st) if o == 'ok' else o
        ok2 = isinstance(s2, dict) and [r[:3] for r in s2['rows']] == [['예매', 'A열 8번', ''], ['양도', 'A열 9번', '→ 친구']] and '+ 예매 기록' in s2['btns']
        check(f"회차 창 내 기록({nm}): 두 장 — 줄 둘(날짜 창 순서), 양도 '→ 이름'", ok2, s2)
        r2 = await tap_and_read('2026-12-27', '14:00', card, 1)
        r2b = await tap_and_read('2026-12-27', '14:00', card, '+ 예매 기록')
        check(f"회차 창 내 기록({nm}): 둘째 줄 → 둘째 표, '+ 예매 기록' → 새 표", r2 == [True, 'h3', False] and r2b == [True, None, False], [r2, r2b])
    # 표 없는 회차 — 앞으로 '예매 기록', 지난 '관람 기록', 표 줄 없음
    nr = await evs(f"""(()=>{{const w=catalog('all').works.find(x=>x.id==='{W}'); const s=rowsOf(w).find(x=>x.date>='2026-12-01'&&x.date!=='2026-12-26'&&x.date!=='2026-12-27');
      const rd=()=>[document.querySelectorAll('#ev-sheet-body .tk-row').length, [...document.querySelectorAll('#ev-sheet-body .ev-foot .ev-btn')].map(x=>x.textContent.trim())];
      const keep=todayStr; todayStr='2026-11-30'; openEvSess('{W}',s.date,s.time||'',s._showId||'',-1); const a=rd();
      todayStr='2027-06-01'; openEvSess('{W}',s.date,s.time||'',s._showId||'',-1); const p=rd(); todayStr=keep; closeEvSheet(); return [a,p]}})()""")
    check("회차 창: 표 없는 회차는 표 줄 없음·'+ 예매 기록'(앞으로) / '+ 관람 기록'(지난)",
          isinstance(nr, list) and nr[0][0] == 0 and '+ 예매 기록' in nr[0][1] and nr[1][0] == 0 and '+ 관람 기록' in nr[1][1], nr)
    await evs("closeOverlays(); closeSearch(); localStorage.clear()")
    check('페이지 오류 없음 (회차 창 내 기록 11/30)', not errs, '; '.join(errs)[:200])
    await pg.close()


# 11/30 디자이너 시안 B2 + D1 — 찾기 카드: 알약 [목록|달력|+ 내 일정], 작은 달력(상자 없음·숫자 요일색만·칸에 이모지·내 표 점·내 다른 일정 회색),
# 그날 상자 흰 상자 없음(위 가는 선), 아래 목록은 작품별 묶음(머리 + 여러 회차 이벤트 한 줄), 줄은 날짜(하루 한 번)·시각·캐스팅, ●/○ 는 시각 바로 아래
async def mcalB2D1_1130(b):
    pg, errs = await page(b)
    e = pg.evaluate
    async def es(js):
        try: return await e(js)
        except Exception as ex: return 'ERR ' + str(ex).splitlines()[0][:160]
    await e("localStorage.removeItem(MYCAL_KEY); localStorage.removeItem(MYMINE_KEY)")
    await e("openSearch()"); await settle(pg, 1500)
    # 앞으로 회차가 두 작품 이상이고, 한 작품에 같은 날 두 회차가 있는 배우
    # (같은 날 두 회차가 있는 첫 작품에 다른 날 회차가 넷 이상)
    who = await es("""async()=>{await ensureCatalog(); const acts=new Map(), per=new Map();
      catalog('all').works.forEach(w=>rowsOf(w).forEach(s=>{if(s.date<todayStr)return; getActorFields(s).forEach(k=>{const n=s[k]; if(!n)return;
        if(!acts.has(n))acts.set(n,new Set()); acts.get(n).add(w.id); const key=n+'|'+w.id; if(!per.has(key))per.set(key,[]); per.get(key).push(s);})}));
      const ok=n=>{const ws=[...per.entries()].filter(([k])=>k.split('|')[0]===n).map(([k,ss])=>ss.sort((a,b)=>(a.date+(a.time||'')).localeCompare(b.date+(b.time||''))));
        const firstDup=ws.map(ss=>{const c={}; ss.forEach(s=>c[s.date]=(c[s.date]||0)+1); const d=Object.keys(c).filter(d=>c[d]>=2).sort()[0]; return d?{d,ss}:null}).filter(Boolean).sort((a,b)=>a.d.localeCompare(b.d))[0];
        return firstDup && firstDup.ss.filter(s=>s.date!==firstDup.d).length>=4};
      const m=[...acts.entries()].find(([n,ws])=>ws.size>1&&ok(n)); return m&&m[0]}""")
    # 찾기 칸에 치고 결과를 눌러 연다
    await pg.fill('#srch-q', who or ''); await pg.wait_for_timeout(600)
    await es(f"""(()=>{{const h=[...document.querySelectorAll('#srch-results .flt-hit')].find(x=>(x.getAttribute('onclick')||'').includes("'actor'")&&x.textContent.includes({json.dumps(who)})); if(h) h.click(); return !!h}})()""")
    await pg.wait_for_timeout(400)
    # 1. 알약 세 상태
    st = """(()=>{const s=document.querySelector('.srch-sess .mc-seg'); const bs=s?[...s.querySelectorAll('button')]:[]; const c=document.querySelector('.srch-sess .mc-mine');
      return [bs.map(x=>x.textContent.trim()).join('|'), bs.findIndex(x=>x.classList.contains('on')), !!document.querySelector('.mycal'), !!document.querySelector('.mycal.cmp'), myCalMode(), c?(c.textContent.trim()+(c.classList.contains('on')&&c.getAttribute('aria-pressed')==='true'?':on':c.getAttribute('aria-pressed')==='false'?':off':':?')):null]})()"""
    tap = lambda i: es(f"(()=>{{const b=document.querySelectorAll('.srch-sess .mc-seg button')[{i}]; if(b) b.click(); return !!b}})()")
    chip = lambda: es("(()=>{const c=document.querySelector('.srch-sess .mc-mine'); if(c) c.click(); return !!c})()")
    seq = [await es(st)]
    await tap(1); seq.append(await es(st))
    await chip(); seq.append(await es(st))
    await es("(()=>{const c=document.querySelector('.mycal .mc-day'); if(c) c.click()})()")
    await tap(0); seq.append(await es(st)); seq.append(await es("_myCalSel"))
    await tap(1); seq.append(await es(st))
    L = '목록|달력'
    check("B2 알약(12/1 칩 분리): 칩 '내 일정'(.on·aria-pressed) + [목록|달력] — 목록=달력 끔·달력+칩 끔='cal'·칩 켬='cmp', 목록이면 고른 날 풀림, 칩은 목록 갔다 와도 그대로",
          seq == [[L, 0, False, False, '', '내 일정:off'], [L, 1, True, False, 'cal', '내 일정:off'], [L, 1, True, True, 'cmp', '내 일정:on'], [L, 0, False, False, '', '내 일정:on'], None, [L, 1, True, True, 'cmp', '내 일정:on']], seq)
    if not isinstance(seq[-1], list) or seq[-1][3] is not True:
        await es("localStorage.setItem(MYCAL_KEY,'cmp'); localStorage.setItem(MYMINE_KEY,'1'); renderSearch()")
    # 꾸며 넣기 — 이 카드 첫 작품 W: 같은 날 두 회차 날 D2(첫 회차 예매), 회차 r1·r2(여러 회차 이벤트), r3(이 회차만 이벤트·예매), 미정 회차 하나,
    # 다른 작품 회차 날 X 에 내 일정(기타 📌) — '+ 내 일정'일 때만 회색 이모지
    seed = await es("""(()=>{const T=_myCalT; const fut=T.shown.filter(x=>x.s.date>=todayStr).sort((a,b)=>(a.s.date+(a.s.time||'')).localeCompare(b.s.date+(b.s.time||'')));
      const by={}; fut.forEach(x=>{const k=x.w.id+'|'+x.s.date; (by[k]=by[k]||[]).push(x)}); const dup=Object.values(by).find(a=>a.length>=2);
      const W=dup[0].w, ws=fut.filter(x=>x.w.id===W.id), other=fut.filter(x=>x.w.id!==W.id);
      const D2=dup[0].s.date;
      // 12/5: 날짜마다 첫 회차만 — r1·r2·r3·미정 회차가 같은 날이면(하루 두 회차) 미정 칸에 r3 표 이모지가 같이 떠 오늘 날짜·실제 데이터에 따라 FAIL 했다.
      // 규칙(미정 회차 날엔 이모지 없음)은 그대로, 서로 다른 날로만 고른다
      const used=new Set([D2]), rest=ws.filter(x=>!used.has(x.s.date)&&used.add(x.s.date));
      const r1=rest[0], r2=rest[1], r3=rest[2], tn=rest[3]||other.find(x=>!used.has(x.s.date))||other[0], X=(other[1]||other[0]).s.date;
      window._gB=getAttended; window._cB=getCustom; window._eB=eventsOf;
      const rec=(x,o)=>({appId:x.w.id,date:x.s.date,time:x.s.time||'',showId:x.s._showId||'',status:'예매',...o});
      getAttended=()=>{const a={..._gB()}; [[dup[0],{}],[r3,{}],[tn,{tentative:true}]].forEach(([x,o])=>{a[x.s.date]=(a[x.s.date]||[]).concat([rec(x,o)])}); return a;};
      getCustom=()=>_cB().concat([{id:987671,date:X,name:'병원',time:'09:00',kind:'etc',icon:'📌'}]);
      eventsOf=w=>w.id!==W.id?_eB(w):_eB(w).concat([{name:'시험 위크',startDate:r1.s.date,endDate:r2.s.date},{name:'시험 단독 무대인사',startDate:r3.s.date,endDate:r3.s.date,times:[r3.s.time||'']}]);
      window._B={W:W.id,D2,t1:dup[0].s.time||'',t2:dup[1].s.time||'',r1:r1.s.date,r2:r2.s.date,r3:r3.s.date,t3:r3.s.time||'',tn:tn.s.date,tnW:tn.w.id,X};
      _myCalYM=D2.slice(0,7); renderSearch(); return window._B})()""")
    # 2. 날짜 숫자에 작품색 없음 — 보통 굵기, 일 #c06060·토 --sat·나머지 --text1(11/30 시안 E1, 예전 --text2 — 회차 없는 날은 투명도로 흐림) (오늘은 --on-custom: 라이트 흰·다크 진한 글자, 12/5), 라이트·다크
    num = await es("""(()=>{const out=[]; for(const light of [true,false]){ document.body.classList.toggle('light',light);
      const probe=document.createElement('span'); document.body.appendChild(probe); const col=c=>{probe.style.color='';probe.style.color=c;return getComputedStyle(probe).color};
      const want={sun:col('var(--sun)'), sat:col('var(--sat)'), d:col('var(--text1)'), today:col('var(--on-custom)')}; const dimW={sun:col('color-mix(in srgb, var(--sun) 50%, var(--text-dim))'), sat:col('color-mix(in srgb, var(--sat) 50%, var(--text-dim))'), d:col('var(--text-dim)')}; const bad=[]; const cells=[...document.querySelectorAll('.mycal .mc-day')];
      if(!cells.length) bad.push('no cells');
      cells.forEach(c=>{const n=c.querySelector('.mc-n'); if(!n){bad.push('no .mc-n');return;} const cs=getComputedStyle(n);
        const k=c.classList.contains('today')?'today':c.classList.contains('sun')?'sun':c.classList.contains('sat')?'sat':'d';
        const w=(k!=='today'&&!c.classList.contains('on'))?dimW[k]:want[k]; if(cs.color!==w) bad.push(c.dataset.ds+' '+k+' '+cs.color); if(cs.fontWeight!==(c.classList.contains('on')?'700':'400')) bad.push(c.dataset.ds+' w'+cs.fontWeight);});
      probe.remove(); out.push(bad.slice(0,4));} document.body.classList.remove('light'); return out})()""")
    check('B2 달력: 날짜 숫자에 작품색 없음(요일색만, 굵기는 회차 있는 날 600·없는 날 400 — 12/1, 라이트·다크)', num == [[], []], num)
    # 3. 칸(11/30 시안 E1 로 고침): 내 표 회차 = 그 작품 이모지(점 없음), 미정·표 없는 회차 = 이모지 없음(진한 숫자), 내 다른 일정 = 컬러 이모지('+ 내 일정'일 때만)
    cell = """(()=>{const c=ds=>document.querySelector(`.mycal .mc-day[data-ds="${ds}"]`); const W=catalog('all').works.find(w=>w.id===_B.W), TW=catalog('all').works.find(w=>w.id===_B.tnW);
      const ic=(ds,icon)=>{const x=c(ds); return x?[...x.querySelectorAll('.mc-r i')].filter(i=>i.textContent.includes(icon)).length:-1};
      const x=c(_B.X), pin=x&&[...x.querySelectorAll('.mc-r i')].find(i=>i.textContent.includes('📌'));
      return [ic(_B.D2,W.icon)===1, ic(_B.r3,W.icon)===1, ic(_B.tn,TW.icon)===0&&c(_B.tn).classList.contains('on'), ic(_B.r1,W.icon)===0&&c(_B.r1).classList.contains('on'),
        !!pin&&!pin.classList.contains('g')&&getComputedStyle(pin).filter==='none', !!c(_B.D2)&&!c(_B.D2).style.getPropertyValue('--c')&&!document.querySelector('.mycal .mc-grid u')]})()"""
    c1 = await es(cell)
    await chip(); c2 = await es(cell); await chip()   # 내 일정 끔 → 재고 → 켬
    check('B2→E1 달력 칸: 내 표 회차만 작품 이모지(점 없음·미정·표 없음은 숫자만), 내 다른 일정은 컬러 이모지(+ 내 일정일 때만)',
          c1 == [True, True, True, True, True, True] and isinstance(c2, list) and c2[:4] == [True, True, True, True] and c2[4] is False, [seed, c1, c2])
    # 4~7 은 목록 모드에서(12/1 — 달력 모드엔 목록이 없다). 8 전에 + 내 일정으로 돌린다
    await es("setMyCal('')")
    # 4. 12/3: 작품별 묶음 대신 날짜순 한 목록 — 맨 위 요약 줄(.ml-run) 하나에 여러 회차 이벤트(기간, 작품 둘 이상이면 작품 아이콘), 줄마다 작품 아이콘·이름
    grp = await es("""(()=>{const sess=document.querySelector('.srch-sess'); if(!sess) return 'no sess'; const kids=[...sess.children].filter(k=>k.matches('.ml-run,.srch-row:not(.ml-mine)'));
      const runs=kids.filter(k=>k.classList.contains('ml-run')), rows=kids.filter(k=>!k.classList.contains('ml-run'));
      const W=catalog('all').works.find(w=>w.id===_B.W); const evl=runs[0]?(runs[0].querySelector('.ml-evl')||{}).textContent||'':'';
      const keys=rows.map(r=>r.dataset.ds); const md=ds=>ds.slice(5,7)+'/'+ds.slice(8,10);   // 12/6 B10 부터 날짜는 MM/DD
      const multi=new Set(rows.map(r=>r.dataset.w)).size>1;
      return [runs.length===1, kids[0]===runs[0], keys.join()===[...keys].sort().join(), multi, rows.every(r=>!!r.querySelector('.ml-c .ml-mn')),
        evl.includes('시험 위크')&&evl.includes(md(_B.r1))&&!!runs[0].querySelector('.ml-evl i')&&runs[0].textContent.includes(W.icon), !evl.includes('시험 단독')]})()""")
    check('B2 목록(12/3 날짜순): 맨 위 요약 줄 하나(여러 회차 이벤트·기간·작품 아이콘), 줄은 날짜순·줄마다 작품 아이콘·이름', grp == [True] * 7, [seed, grp])
    # 5. 같은 날 둘째 회차는 날짜 칸 비움, 구분선은 날짜 사이에만
    d2 = await es("""(()=>{const rs=[...document.querySelectorAll(`.srch-sess > .srch-row[data-ds="${_B.D2}"]`)].filter(r=>r.dataset.w===_B.W); if(rs.length<2) return 'n'+rs.length;
      const d=r=>(r.querySelector('.ml-d')||{textContent:'?'}).textContent.trim(), bt=r=>getComputedStyle(r).borderTopWidth;
      return [d(rs[0]).startsWith(_B.D2.slice(5).replace('-','/')), d(rs[1])==='', bt(rs[0])!=='0px', bt(rs[1])==='0px']})()""")
    check('B2 목록: 같은 날 둘째 회차는 날짜 칸 비움, 구분선은 날짜 사이에만', d2 == [True, True, True, True], d2)
    # 6. 이 회차만 이벤트(캐스팅 아래 회색 글)가 있어도 ●는 시각 바로 아래
    mk = await es("""(()=>{const r=[...document.querySelectorAll(`.srch-sess > .srch-row[data-ds="${_B.r3}"]`)].find(x=>x.dataset.w===_B.W&&(x.querySelector('.ml-t')||{}).textContent===_B.t3); if(!r) return 'no row';
      const tt=r.querySelector('.ml-t'), m=r.querySelector('.ml-mark'), em=r.querySelector('.ml-c em'); if(!m||!tt) return 'no mark/time'; const t=tt.getBoundingClientRect(), k=m.getBoundingClientRect();
      return [!!em&&em.textContent.includes('시험 단독 무대인사'), Math.round(k.top-t.bottom), Math.abs(k.left-t.left)<1.5, !!em&&getComputedStyle(em).color!==getComputedStyle(tt).color]})()""")
    check('B2 목록: 이 회차만 이벤트는 캐스팅 아래 회색 글, 그래도 ●는 시각 바로 아래(0~4px)', isinstance(mk, list) and mk[0] and 0 <= mk[1] <= 4 and mk[2] and mk[3], mk)
    # 7. 줄마다 이벤트 칩·'이벤트 N' 없음(작품 아이콘·이름은 12/3 부터 여러 작품일 때 줄마다 — 4번에서 확인)
    ch = await es("""(()=>{const rs=[...document.querySelectorAll('.srch-sess > .srch-row')]; return [rs.length>0, rs.filter(r=>r.querySelector('.srch-tag,.srch-evs,.ml-w')).length, rs.filter(r=>/이벤트\\s*\\d/.test(r.textContent)).length]})()""")
    check("B2 목록: 줄마다 이벤트 칩·'이벤트 N' 없음", ch == [True, 0, 0], ch)
    # 8. 그날 상자 = D1: 흰 상자 없음(바탕 투명·모서리 없음), 위 가는 선, 머리 줄에 '목록에서 보기 ›'·✕, 달력도 상자 없음
    dy = await es("""(()=>{localStorage.setItem(MYCAL_KEY,'cmp'); localStorage.setItem(MYMINE_KEY,'1'); _myCalSel=_B.D2; renderSearch(); const d=document.querySelector('.mycal .mg-day'), cal=document.querySelector('.mycal'); if(!d) return 'no box'; const cs=getComputedStyle(d), cc=getComputedStyle(cal);
      const hd=d.querySelector('.mg-hd'); const tr=c=>c==='rgba(0, 0, 0, 0)'||c==='transparent';
      return [tr(cs.backgroundColor), cs.borderTopLeftRadius==='0px', cs.borderTopWidth==='1px', ['Left','Right','Bottom'].every(s=>cs['border'+s+'Width']==='0px'),
        !!hd&&!!hd.querySelector('.mg-go')&&!!hd.querySelector('button[aria-label]'), tr(cc.backgroundColor)&&cc.borderTopWidth==='0px']})()""")
    check("D1 그날 상자: 흰 상자 없음(투명·모서리 없음)·위 가는 선만, 머리 줄에 '목록에서 보기 ›'·✕, 달력도 상자 없음", dy == [True] * 6, dy)
    await es("getAttended=_gB; getCustom=_cB; eventsOf=_eB; localStorage.removeItem(MYCAL_KEY); localStorage.removeItem(MYMINE_KEY); closeSearch()")
    check('페이지 오류 없음 (B2·D1 11/30)', not errs, '; '.join(errs)[:200])
    await pg.close()


# 11/30: 찾기 카드 작은 달력도 옆으로 밀면 ‹ › 와 같다 (첫 화면 달력과 같은 판정 — 가로 60px·세로의 1.5배·700ms, 왼쪽 = 다음 달).
# 격자 위에서만 — 그날 상자 위에서 민 것은 무시(12/1 달력 모드엔 목록 없음). 배우 카드·작품 카드 각각, 찾기 칸에 쳐서 결과를 눌러 연다
async def mcalSwipe1130(b):
    pg, errs = await page(b, touch=True)
    e = pg.evaluate
    async def es(js, arg=None):
        try: return await e(js, arg) if arg is not None else await e(js)
        except Exception as ex: return 'ERR ' + str(ex).splitlines()[0][:160]
    await e("localStorage.setItem(MYCAL_KEY,'cal'); localStorage.setItem(MYMINE_KEY,'')")
    await e("openSearch()"); await settle(pg, 1500)
    lab = "(()=>{const h=document.querySelector('.mycal .mc-hd span'); return h?h.textContent.trim():null})()"
    # 셀렉터로 고른 요소에서 터치 시작·끝 (터치는 맨 안쪽 요소에서 일어나 위로 올라간다)
    async def swipe(sel, x1, x2, y1=300, y2=300, ms=0):
        r = await es("""async([sel,x1,x2,y1,y2,ms])=>{const el=document.querySelector(sel); if(!el) return 'no '+sel;
          const mk=(x,y)=>new Touch({identifier:1,target:el,clientX:x,clientY:y});
          el.dispatchEvent(new TouchEvent('touchstart',{touches:[mk(x1,y1)],changedTouches:[mk(x1,y1)],bubbles:true}));
          if(ms) await new Promise(r=>setTimeout(r,ms));
          el.dispatchEvent(new TouchEvent('touchend',{touches:[],changedTouches:[mk(x2,y2)],bubbles:true}));
          const g=document.querySelector('.mycal .mc-grid'); window._swAnim=!!g&&!!g.getAnimations&&g.getAnimations().length>0; return true}""", [sel, x1, x2, y1, y2, ms])
        await pg.wait_for_timeout(300)
        return r
    def nxt(lb, d):
        m = re.match(r'(\d+)년 (\d+)월', lb or '')
        if not m: return None
        y, mo = int(m[1]), int(m[2]) + d
        y += (mo - 1) // 12; mo = (mo - 1) % 12 + 1
        return f'{y}년 {mo}월'
    async def run(card):
        cell = '.mycal .mc-grid .mc-day:nth-of-type(10)'
        m0 = await es(lab)
        await swipe(cell, 300, 100)
        anim = await es("window._swAnim")   # 터치 끝난 바로 그때 새 격자에 애니메이션
        m1 = await es(lab)
        await swipe(cell, 100, 300); m2 = await es(lab)
        await swipe(cell, 100, 300); m3 = await es(lab)
        await swipe(cell, 300, 100)
        check(f'작은 달력 스와이프({card}): 왼쪽 → 다음 달', m0 and m1 == nxt(m0, 1) and m2 == m0, [m0, m1, m2])
        check(f'작은 달력 스와이프({card}): 오른쪽 → 이전 달', m0 and m3 == nxt(m0, -1), [m0, m3])
        a = await es(lab)
        await swipe(cell, 300, 250); s1 = await es(lab)          # 50px — 짧음
        await swipe(cell, 200, 300, 200, 300); s2 = await es(lab)  # 가로 100 · 세로 100 — 세로에 가까움
        await swipe(cell, 300, 100, 300, 300, 800); s3 = await es(lab)  # 800ms — 느림
        check(f'작은 달력 스와이프({card}): 짧게·세로로·느리게 밀면 그대로', a and [s1, s2, s3] == [a] * 3, [a, s1, s2, s3])
        await es("(()=>{const c=document.querySelector('.mycal .mc-day.on'); if(c) c.click()})()"); await pg.wait_for_timeout(200)
        b0 = await es(lab)
        r2 = await swipe('.mycal .mg-day .mg-row', 300, 100); l2 = await es(lab)
        await es("myCalPick(null)")
        # 12/1: 달력 모드엔 아래 목록이 없어 그날 상자 위만 본다
        check(f'작은 달력 스와이프({card}): 그날 상자 위에서 밀면 그대로', r2 is True and l2 == b0, [r2, b0, l2])
        return anim
    who = await es("""async()=>{await ensureCatalog(); const acts=new Map(); catalog('all').works.forEach(w=>rowsOf(w).forEach(s=>{if(s.date<todayStr)return; getActorFields(s).forEach(k=>{const n=s[k]; if(!n)return; if(!acts.has(n))acts.set(n,new Set()); acts.get(n).add(w.id)})}));
      const m=[...acts.entries()].find(([n,ws])=>ws.size>1); return m&&m[0]}""")
    await pg.fill('#srch-q', who or ''); await pg.wait_for_timeout(600)
    await es(f"""(()=>{{const h=[...document.querySelectorAll('#srch-results .flt-hit')].find(x=>(x.getAttribute('onclick')||'').includes("'actor'")&&x.textContent.includes({json.dumps(who)})); if(h) h.click(); return !!h}})()""")
    await pg.wait_for_timeout(400)
    anim = await run('배우 카드')
    check('작은 달력 스와이프: 넘길 때 미끄러지는 효과', anim is True, anim)
    wk = await es("""(()=>{const w=catalog('all').works.find(w=>rowsOf(w).filter(s=>s.date>=todayStr).length>3); return w&&[w.id,w.name]})()""")
    await pg.fill('#srch-q', ''); await pg.wait_for_timeout(200)
    await pg.fill('#srch-q', (wk or ['', ''])[1]); await pg.wait_for_timeout(600)
    await es(f"""(()=>{{const h=[...document.querySelectorAll('#srch-results .flt-hit')].find(x=>(x.getAttribute('onclick')||'').includes("'work'")&&(x.getAttribute('onclick')||'').includes({json.dumps((wk or [''])[0])})); if(h) h.click(); return !!h}})()""")
    await pg.wait_for_timeout(400)
    await run('작품 카드')
    await es("localStorage.removeItem(MYCAL_KEY); localStorage.removeItem(MYMINE_KEY); closeSearch()")
    check('페이지 오류 없음 (작은 달력 스와이프 11/30)', not errs, '; '.join(errs)[:200])
    await pg.close()


# 11/30 디자이너 시안 E1: 작은 달력 칸 한 주 한 줄(숫자 옆 이모지, 칸 30px) · 회차 없는 날 칸째 흐림(숫자 .38·이모지 .5) ·
# 이모지 = 전부 내 것(그날 상자에서 칠해지는 표 + 기타 내 일정, 컬러) · 표 없는 회차 날은 이모지 없이 진한 숫자 · 보라 점 없음 ·
# 3개면 작게, 4개부터 2개 + '+N' · 고른 날은 옅은 보라 테두리(채움 없음). 찾기 칸에 쳐서 배우 카드를 열고 기록·내 일정 꾸며 넣기
async def mcalE1_1130(b):
    pg, errs = await page(b)
    e = pg.evaluate
    async def es(js):
        try: return await e(js)
        except Exception as ex: return 'ERR ' + str(ex).splitlines()[0][:160]
    await e("localStorage.setItem(MYCAL_KEY,'cmp'); localStorage.setItem(MYMINE_KEY,'1')")
    await e("openSearch()"); await settle(pg, 1500)
    # 앞으로 회차가 두 작품 이상, 한 달에 회차 날이 다섯 이상인 배우
    who = await es("""async()=>{await ensureCatalog(); const acts=new Map(); catalog('all').works.forEach(w=>rowsOf(w).forEach(s=>{if(s.date<=todayStr)return; getActorFields(s).forEach(k=>{const n=s[k]; if(!n)return;
        if(!acts.has(n))acts.set(n,{ws:new Set(),ds:{}}); const a=acts.get(n); a.ws.add(w.id); const ym=s.date.slice(0,7); (a.ds[ym]=a.ds[ym]||new Set()).add(s.date)})}));
      const m=[...acts.entries()].find(([n,a])=>a.ws.size>1&&Object.values(a.ds).some(x=>x.size>=5)); return m&&m[0]}""")
    await pg.fill('#srch-q', who or ''); await pg.wait_for_timeout(600)
    await es(f"""(()=>{{const h=[...document.querySelectorAll('#srch-results .flt-hit')].find(x=>(x.getAttribute('onclick')||'').includes("'actor'")&&x.textContent.includes({json.dumps(who)})); if(h) h.click(); return !!h}})()""")
    await pg.wait_for_timeout(400)
    if await es("myCalMode()") != 'cmp':
        await es("localStorage.setItem(MYCAL_KEY,'cmp'); localStorage.setItem(MYMINE_KEY,'1'); renderSearch()")
    # 꾸며 넣기 — 회차 날 A(카드 회차 예매 + 다른 작품 예매 + 기타 🍽️), B(표 없음), T(미정), S(예매 한 장), X(양도),
    # 회차 없는 날 C(다른 작품 기록 둘 + 공연 내 일정 🎤 + 기타 📌 = 넷), E(기타 🕊️ 하나)
    seed = await es("""(()=>{const T=_myCalT; const fut=T.shown.filter(x=>x.s.date>todayStr).sort((a,b)=>(a.s.date+(a.s.time||'')).localeCompare(b.s.date+(b.s.time||'')));
      const byM={}; fut.forEach(x=>{const ym=x.s.date.slice(0,7); (byM[ym]=byM[ym]||new Set()).add(x.s.date)}); const ym=Object.keys(byM).sort().find(k=>byM[k].size>=5);
      const days=[...byM[ym]].sort(), first=d=>fut.filter(x=>x.s.date===d)[0];
      const [A,B,Tn,S,X]=days; const free=[]; for(let d=1;d<=28;d++){const ds=ym+'-'+String(d).padStart(2,'0'); if(ds>todayStr&&!T.shown.some(x=>x.s.date===ds)) free.push(ds);}
      const [C,E]=free; const mine=new Set(T.shown.map(x=>x.w.id)); const other=catalog('all').works.find(w=>!mine.has(w.id));
      window._gE=getAttended; window._cE=getCustom;
      const rec=(x,o)=>({appId:x.w.id,date:x.s.date,time:x.s.time||'',showId:x.s._showId||'',status:'예매',...o});
      const R={}; const put=(d,r)=>{(R[d]=R[d]||[]).push(r)};
      put(A,rec(first(A),{})); put(A,{appId:other.id,date:A,time:'00:30',status:'예매'});
      put(Tn,rec(first(Tn),{tentative:true})); put(S,rec(first(S),{})); put(X,rec(first(X),{status:'양도',transferred:true}));
      put(C,{appId:other.id,date:C,time:'10:00',status:'예매'}); put(C,{appId:other.id,date:C,time:'11:00',status:'예매'});
      getAttended=()=>{const a={..._gE()}; [A,B,Tn,S,X,C,E].forEach(d=>{a[d]=R[d]||[]}); return a;};
      const cs=[[A,'송년회','23:30','etc','🍽️'],[C,'콘서트','12:00','show','🎤'],[C,'병원','13:00','etc','📌'],[E,'점심','12:00','etc','🕊️']];
      getCustom=()=>_cE().filter(e=>![A,B,Tn,S,X,C,E].some(d=>customOn([e],d).length)).concat(cs.map(([d,n,t,k,i],j)=>({id:987700+j,date:d,name:n,time:t,kind:k,icon:i})));
      window._E={A,B,T:Tn,S,X,C,E,ym,wi:first(A).w.icon,si:first(S).w.icon,oi:other.icon}; _myCalYM=ym; _myCalSel=null; renderSearch(); return window._E})()""")
    # 칸 하나 읽기 — 이모지 수(+N 포함), 보이는 이모지, +N 글, 숫자 투명도, 이모지 줄 투명도, 회색·점, 이모지 크기
    cell = """(ds=>{const c=document.querySelector(`.mycal .mc-day[data-ds="${ds}"]`); if(!c) return 'no cell '+ds; const n=c.querySelector('.mc-n'), r=c.querySelector('.mc-r');
      const ic=r?[...r.querySelectorAll('i')]:[], sm=r&&r.querySelector('small'), more=sm?+sm.textContent.replace('+',''):0;
      return {cnt:ic.length+more, ic:ic.map(i=>i.textContent), more:sm?sm.textContent:'', no:+getComputedStyle(n).opacity, ro:r?+getComputedStyle(r).opacity:null,
        grey:ic.some(i=>i.classList.contains('g')||getComputedStyle(i).filter!=='none'||+getComputedStyle(i).opacity<1), dot:!!c.querySelector('u'), small:ic.length?parseFloat(getComputedStyle(ic[0]).fontSize):0}})"""
    async def cells():
        return await es(f"""(()=>{{const f={cell}; const o={{}}; Object.entries(_E).forEach(([k,d])=>{{if(/^[ABTSXCE]$/.test(k)) o[k]=f(d)}}); return o}})()""")
    cm = await cells()
    # 1. 한 줄 칸 높이 (시안 30px)
    hs = await es("[...document.querySelectorAll('.mycal .mc-day')].map(c=>Math.round(c.getBoundingClientRect().height))")
    check('E1 칸: 한 주 한 줄(칸 높이 28~32px, 시안 30)', isinstance(hs, list) and len(hs) > 0 and all(28 <= h <= 32 for h in hs), sorted(set(hs)) if isinstance(hs, list) else hs)
    ok = isinstance(cm, dict) and all(isinstance(v, dict) for v in cm.values())
    # 2. 회차 없는 날은 흐림(숫자는 12/1부터 투명도 대신 --text-dim — B2 검사에서 색 확인·이모지 .5), 회차 날은 진함
    dim = ok and all(cm[k]['no'] == 1 and cm[k]['ro'] is not None and abs(cm[k]['ro'] - .5) < .02 for k in 'CE') and all(cm[k]['no'] == 1 for k in 'ABTSX')
    check('E1 칸: 회차 없는 날은 흐림(숫자 --text-dim·이모지 .5), 회차 날 숫자는 진함', dim, cm)
    # 3. 표 없는 회차 날(B)·미정(T)·양도(X)는 이모지 없이 진한 숫자
    check('E1 칸: 표 없는 회차 날은 이모지 없이 진한 숫자(미정·양도도 이모지 없음)', ok and all(cm[k]['cnt'] == 0 and cm[k]['no'] == 1 for k in 'BTX'), ok and {k: cm[k] for k in 'BTX'})
    # 4. 내 표 날·내 다른 일정은 컬러 이모지(회색 없음) — A: 카드 작품·다른 작품·🍽️, S: 예매 한 장, E: 🕊️
    col = ok and isinstance(seed, dict) and cm['A']['ic'] == [seed['wi'], seed['oi'], '🍽️'] and cm['S']['ic'] == [seed['si']] and cm['E']['ic'] == ['🕊️'] and not any(v['grey'] for v in cm.values())
    check('E1 칸: 내 표 날·내 다른 일정은 컬러 이모지(회색 없음)', col, ok and {k: cm[k]['ic'] for k in 'ASE'})
    # 5. 보라 점 없음
    dots = await es("[document.querySelectorAll('.mycal .mc-grid u').length, /[●○]/.test(document.querySelector('.mycal .mc-grid').textContent)]")
    check('E1 칸: 보라 점(●/○) 없음', dots == [0, False], dots)
    # 6. 셋이면 작게, 넷부터 2개 + '+N'
    nn = ok and isinstance(seed, dict) and cm['C']['ic'] == [seed['oi'], seed['oi']] and cm['C']['more'] == '+2' and 0 < cm['A']['small'] < cm['S']['small']
    check("E1 칸: 셋이면 작게, 넷 이상이면 두 개 + '+N'", nn, ok and [cm['C'], cm['A']['small'], cm['S']['small']])
    # 7. 고른 날 = 칸 전체 연회색 테두리(채움 없음) — 그 주에 막대가 있으면 .mc-selbg 가 숫자 칸 위~막대 줄 아래까지 감싼다(12/4)
    sel = await es("""(()=>{myCalPick(_E.A); const c=document.querySelector('.mycal .mc-day.sel'); if(!c) return 'no sel'; const cs=getComputedStyle(c);
      const bg=document.querySelector('.mycal .mc-selbg'), cr=c.getBoundingClientRect();
      const ring = bg ? (()=>{const b=bg.getBoundingClientRect(), w=bg.parentNode.getBoundingClientRect(); return getComputedStyle(bg).borderTopWidth==='2px' && Math.abs(b.top-cr.top)<2 && b.bottom>=w.bottom && Math.abs(b.left-cr.left)<2 && Math.abs(b.right-cr.right)<2})() : cs.boxShadow.includes('inset');
      const r=[c.dataset.ds===_E.A, cs.backgroundColor==='rgba(0, 0, 0, 0)', ring]; myCalPick(_E.A); return r})()""")
    check('E1 칸: 고른 날은 칸 전체 연회색 테두리(막대 줄까지), 채움 없음', sel == [True, True, True], sel)
    # 8. 그날 상자에서 ● 예매 줄(+ 기타 내 일정 줄) 수 = 그날 칸 이모지 수 — '+ 내 일정'·'달력' 둘 다 (A 는 12/26 처럼 표 두 장인 날). 12/5 줄 바탕은 없앰 → 예매 표시로 센다
    cnt = f"""(()=>{{const f={cell}; const out={{}}; ['A','B','T','S','X','C','E'].forEach(k=>{{const ds=_E[k]; _myCalSel=ds; renderSearch(); const box=document.querySelector('.mycal .mg-day');
      const sh=box?[...box.querySelectorAll('.mg-row')].filter(r=>r.querySelector('.ml-mark.book')).length:-1, etc=box?[...box.querySelectorAll('.mg-row.mine')].filter(r=>!r.querySelector('.ml-mk')).length:-1;
      out[k]=[sh, etc, f(ds).cnt]}}); _myCalSel=null; renderSearch(); return out}})()"""
    c1 = await es(cnt)
    await es("document.querySelector('.srch-sess .mc-mine').click()")   # 내 일정 끔(달력만)
    cm2 = await cells(); c2 = await es(cnt)
    await es("document.querySelector('.srch-sess .mc-mine').click()")
    eq = lambda c: isinstance(c, dict) and all(v[0] + v[1] == v[2] for v in c.values())
    check('E1 칸: 그날 상자 예매 줄(+기타 내 일정) 수 = 칸 이모지 수, 표 두 장인 날 둘(+ 내 일정·달력)', eq(c1) and eq(c2) and c1['A'][0] == 2 and c2['A'][0] == 1, [c1, c2])
    check("E1 칸: '달력'이면 이 카드 회차의 내 표만(내 다른 일정 이모지 없음)", isinstance(cm2, dict) and isinstance(seed, dict) and cm2['A']['ic'] == [seed['wi']] and cm2['C']['cnt'] == 0 and cm2['E']['cnt'] == 0, cm2)
    await es("getAttended=_gE; getCustom=_cE; localStorage.removeItem(MYCAL_KEY); localStorage.removeItem(MYMINE_KEY); closeSearch()")
    check('페이지 오류 없음 (E1 칸 11/30)', not errs, '; '.join(errs)[:200])
    await pg.close()


# 12/1 시안 C — 알약 [목록|달력|+ 내 일정] 은 달력을 켜면 달력 머리줄 오른쪽('‹ 달 ›' 은 왼쪽에 모음), 알약 혼자 쓰던 줄 없음.
# 지난 회차 줄은 달력 아래·목록 첫 줄(배우 카드는 첫 묶음 머리) 바로 위. '목록'이면 알약은 목록 위 한 줄 — 지난 회차 없으면 왼쪽에 '회차 N개'.
# 작품 카드 이벤트는 배역 표 마지막 행('이벤트', 배역 이름과 같은 열), 달력과 목록 사이 이벤트 줄 없음. 그날 상자 예매 줄 바탕은 --bg3(회색)
async def mcalC_1201(b):
    pg, errs = await page(b)
    e = pg.evaluate
    async def es(js):
        try: return await e(js)
        except Exception as ex: return 'ERR ' + str(ex).splitlines()[0][:160]
    await e("localStorage.setItem(MYCAL_KEY,'cmp'); localStorage.setItem(MYMINE_KEY,'1')")
    await e("openSearch()"); await settle(pg, 1500)
    # 지난 회차 없는 작품 NP(배역 둘 이상, 앞으로 회차 셋 이상) / 지난 회차 있는 작품 WP / 두 작품 이상이고 지난 회차 있는 배우
    pick = await es("""async()=>{await ensureCatalog(); const ws=catalog('all').works.filter(w=>rowsOf(w).filter(s=>s.date>=todayStr).length>=3);
      const np=ws.find(w=>!rowsOf(w).some(s=>s.date<todayStr)&&new Set(rowsOf(w).flatMap(s=>getActorFields(s))).size>=2), wp=ws.find(w=>rowsOf(w).some(s=>s.date<todayStr));
      const acts=new Map(); catalog('all').works.forEach(w=>rowsOf(w).forEach(s=>{if(s.date<todayStr)return; getActorFields(s).forEach(k=>{const n=s[k]; if(!n)return; if(!acts.has(n))acts.set(n,new Set()); acts.get(n).add(w.id)})}));
      const pa=[...acts.keys()].find(n=>acts.get(n).size>1&&catalog('all').works.some(w=>rowsOf(w).some(s=>s.date<todayStr&&getActorFields(s).some(k=>s[k]===n))));
      return [np&&np.id, np&&np.name, wp&&wp.id, wp&&wp.name, pa]}""")
    np_id, np_name, wp_id, wp_name, actor = pick if isinstance(pick, list) else [None] * 5
    async def open_(q, kind, key):
        await pg.fill('#srch-q', q or ''); await pg.wait_for_timeout(600)
        r = await es(f"""(()=>{{const h=[...document.querySelectorAll('#srch-results .flt-hit')].find(x=>(x.getAttribute('onclick')||'').includes("'{kind}'")&&(x.getAttribute('onclick')||'').includes({json.dumps(key)})); if(h) h.click(); return !!h}})()""")
        await pg.wait_for_timeout(400); return r
    # 달력 켠 상태: [머리줄 안 알약, 달 표시가 알약 왼쪽, ‹ 가 머리줄 왼쪽 끝, 알약 오른쪽 끝 = 머리줄 오른쪽, .srch-list-hd 안 알약 없음,
    #   지난 회차 줄(있으면) = 달력 바로 다음·그다음이 첫 목록 줄/묶음 머리, 지난 회차 줄 수, 알약·달 표시 세로 가운데 같음]
    lay = """(()=>{const sess=document.querySelector('.srch-sess'); if(!sess) return 'no sess'; const hd=sess.querySelector('.mycal .mc-hd'), seg=sess.querySelector('.mc-seg'), nav=hd&&hd.querySelector('.mc-nav');
      if(!hd||!seg||!nav) return 'no hd/seg/nav'; const H=hd.getBoundingClientRect(), S=seg.getBoundingClientRect(), N=nav.getBoundingClientRect(), L=nav.querySelector('span').getBoundingClientRect();
      const lh=[...sess.querySelectorAll('.srch-list-hd')], kids=[...sess.children], cal=sess.querySelector('.mycal'), i=kids.indexOf(cal);
      const firstList=kids.findIndex(k=>k.matches('.srch-row,.ml-run'));
      return [hd.contains(seg), L.right<=S.left, N.left-H.left<=4, Math.abs(S.right-H.right)<1, !lh.some(x=>x.contains(seg)), lh.length===0||(kids[i+1]===lh[0]&&firstList===i+2), lh.length, Math.abs(S.top+S.height/2-(L.top+L.height/2))<3]})()"""
    r_np = await open_(np_name, 'work', np_id); a1 = await es(lay); n1 = await es(NOLIST)
    r_wp = await open_(wp_name, 'work', wp_id); a2 = await es(lay); n2 = await es(NOLIST)
    r_ac = await open_(actor, 'actor', actor); a3 = await es(lay); n3 = await es(NOLIST)
    T = [True] * 6
    check('C 알약: 달력 켜면 알약은 달력 머리줄 오른쪽, 달 표시·‹ › 는 왼쪽, 알약 혼자 쓰던 줄 없음(작품 카드 지난 회차 없음/있음·배우 카드)',
          [r_np, r_wp, r_ac] == [True] * 3 and all(isinstance(x, list) and x[:6] == T and x[7] for x in (a1, a2, a3)) and a1[6] == 0, [pick, a1, a2, a3])
    # 12/1: 달력 모드엔 달력·그날 상자만 — 지난 회차 줄·목록 줄·묶음 머리·이벤트 행 없음(지난 회차 있는 작품·배우도)
    check("C 달력 모드: .mycal 밖에 목록 줄·지난 회차·묶음 머리·이벤트 행 없음(작품 카드 지난 회차 없음/있음·배우 카드)",
          all(isinstance(x, list) and x[6] == 0 for x in (a1, a2, a3)) and [n1, n2, n3] == [0, 0, 0], [n1, n2, n3, a2, a3])
    # '목록' 모드: 알약은 목록 위 한 줄 오른쪽, 지난 회차 없으면 왼쪽에 '회차 N개'(N = 목록 줄 수)
    await es("setMyCal('')"); await pg.wait_for_timeout(200)
    lst = """(()=>{const sess=document.querySelector('.srch-sess'); const hd=sess&&sess.querySelector('.srch-list-hd'), seg=sess&&sess.querySelector('.mc-seg');
      if(!hd||!seg) return 'no hd/seg'; const cnt=hd.querySelector('.srch-list-cnt'), H=hd.getBoundingClientRect(), S=seg.getBoundingClientRect();
      return [!document.querySelector('.mycal'), hd.contains(seg), sess.firstElementChild===hd, Math.abs(S.right-H.right)<1, cnt?cnt.textContent.trim():null, sess.querySelectorAll('.srch-row').length, !!hd.querySelector('.srch-back'),
        hd.nextElementSibling?hd.nextElementSibling.className:null, /지난 회차/.test(hd.textContent)]})()"""
    l3 = await es(lst)
    await open_(np_name, 'work', np_id); l1 = await es(lst)
    await open_(wp_name, 'work', wp_id); l2 = await es(lst)
    ok = all(isinstance(x, list) and x[:4] == [True] * 4 for x in (l1, l2, l3))
    check("C 목록 모드: 알약은 목록 위 한 줄 오른쪽, 지난 회차 없으면 왼쪽 '회차 N개'(N = 목록 줄 수), 있으면 지난 회차 단추",
          ok and l1[4] == f'회차 {l1[5]}개' and not l1[6] and l2[4] is None and l2[6] and l3[4] is None and l3[6], [l1, l2, l3])
    check("C 목록 모드 지난 회차: 목록 위 한 줄, 바로 다음이 목록 첫 줄(배우 카드는 첫 작품 묶음 머리)",
          ok and l2[8] is True and 'srch-row' in (l2[7] or '') and l3[8] is True and 'ml-run' in (l3[7] or ''), [l2, l3])
    # 이벤트 행·목록 줄 이벤트는 목록 모드에서 본다(12/1) — 그대로 목록 모드
    # 작품 카드 이벤트 = 배역 표 마지막 행 — NP 에 이어진 회차 이벤트를 꾸며 넣는다(첫 두 회차 '시험 위크', 다른 날 한 회차만 '시험 단독')
    await open_(np_name, 'work', np_id)
    seed = await es("""(()=>{const W=catalog('all').works.find(w=>w.id===_srchSel.key); const fut=rowsOf(W).filter(s=>s.date>=todayStr).sort((a,b)=>(a.date+(a.time||'')).localeCompare(b.date+(b.time||'')));
      window._eC=window._eC||eventsOf; const r1=fut[0], r2=fut[1], r3=fut.find(s=>s.date>r2.date);
      eventsOf=w=>w.id!==W.id?_eC(w):_eC(w).concat([{name:'시험 위크',startDate:r1.date,endDate:r2.date},{name:'시험 단독',startDate:r3.date,endDate:r3.date,times:[r3.time||'']}]);
      renderSearch(); return [W.id, r1.date, r2.date, r3.date]})()""")
    ev = """(()=>{const card=document.querySelector('#srch-results .srch-card'), cast=card&&card.querySelector('.srch-cast:not(.srch-rw)'); if(!cast) return 'no cast';
      const rows=[...cast.querySelectorAll('.srch-cast-row')], last=rows[rows.length-1], lbl=last&&last.querySelector('.srch-cast-lbl'), role=rows[0].querySelector('.srch-cast-lbl');
      const sess=card.querySelector('.srch-sess'), evl=last&&last.querySelector('.ml-evl'), chip=rows[0].querySelector('.srch-chip');
      return [!!last&&last.classList.contains('srch-ev-row'), lbl?lbl.textContent.trim():null, !!lbl&&!!role&&Math.abs(lbl.getBoundingClientRect().left-role.getBoundingClientRect().left)<1,
        !!evl&&evl.textContent.includes('시험 위크'), !sess.querySelector('.ml-run,.ml-evl'),
        [...sess.querySelectorAll('.srch-row em')].some(x=>x.textContent.includes('시험 단독')), cast.querySelectorAll('.srch-ev-row').length,
        !!evl&&!!chip&&Math.abs(evl.getBoundingClientRect().left-chip.getBoundingClientRect().left)<8]})()"""
    e1 = await es(ev)
    check("C 이벤트: 작품 카드 이벤트는 배역 표 마지막 행('이벤트' 이름표가 배역 이름과 같은 열, 내용은 칩 열), 목록 위 이벤트 줄 없음, 한 회차 이벤트는 그 줄 아래 그대로",
          e1 == [True, '이벤트', True, True, True, True, 1, True], [seed, e1])
    # 12/1: 여러 회차에 이어 걸린 이벤트도 줄마다 붙는다('이벤트' 행 요약과 함께)
    rowev = await es("""(()=>{const [id,a,b2]=%s; const rs=[...document.querySelectorAll('.srch-sess .srch-row')].filter(r=>r.dataset.ds===a||r.dataset.ds===b2);
      return rs.length>=2 && rs.every(r=>[...r.querySelectorAll('em')].some(e=>e.textContent.includes('시험 위크')))})()""" % json.dumps(seed if isinstance(seed, list) else ['', '', '']))
    check('이벤트 줄마다: 이어 걸린 이벤트(시험 위크)도 그 회차 줄마다 붙음', rowev is True, rowev)
    # 배우 칩으로 거르면 이벤트 행도 거른 회차로 셈 — 첫 회차 배우 중 둘째 회차에 없는 사람을 고르면 '시험 위크'(이어진 둘)가 행에서 빠진다
    flt = await es("""(()=>{const W=catalog('all').works.find(w=>w.id===_srchSel.key); const fut=rowsOf(W).filter(s=>s.date>=todayStr).sort((a,b)=>(a.date+(a.time||'')).localeCompare(b.date+(b.time||'')));
      const n=getActorFields(fut[0]).map(k=>fut[0][k]).find(n=>n&&!getActorFields(fut[1]).some(k=>fut[1][k]===n)); if(!n) return 'skip';
      if(fut[0].date===fut[1].date) return 'skip';
      toggleSrchActor(n); const row=document.querySelector('.srch-cast .srch-ev-row'), t=row?row.textContent:''; const r=[n, t.includes('시험 위크 '+evMd(fut[0].date))&&!t.includes(evMd(fut[1].date)), !document.querySelector('.srch-sess .ml-run')];
      toggleSrchActor(n); r.push((document.querySelector('.srch-cast .srch-ev-row')||{textContent:''}).textContent.includes('시험 위크 '+evMd(fut[0].date)+'~'+evMd(fut[1].date))); return r})()""")
    # 12/6 3차 5: 요약은 탭과 같은 규칙(같은 이름 한 번·날짜 모두) — 거르면 보이는 회차 날짜만, 풀면 이벤트 기간
    check('C 이벤트: 배우 칩으로 거르면 이벤트 행도 보이는 회차 날짜만(시험 위크 첫 날만), 풀면 기간으로 돌아옴', flt == 'skip' or (isinstance(flt, list) and flt[1:] == [True, True, True]), flt)
    # 달력 모드로 바꾸면 이벤트 행·목록 줄 이벤트가 없어진다(이벤트는 달력 막대로)
    await es("setMyCal('cmp')")
    ncal = await es("[" + NOLIST + ", !!document.querySelector('.mycal'), [...document.querySelectorAll('#srch-results .srch-sess .srch-row em')].length]")
    check('C 이벤트: 달력 모드엔 배역 표 이벤트 행·목록 줄 이벤트 없음', ncal == [0, True, 0], ncal)
    await es("setMyCal('')")
    await es("eventsOf=_eC; renderSearch()")
    # 12/1 사용자: 샤이닝 이한솔(융·쉐도우 둘 다)을 고르면 칩 둘이 켜지고 회차가 0개 — 여러 배역 배우는 '나오는 회차'로 거른다
    mr = await es("""(()=>{const W=catalog('all').works.find(w=>w.id==='app_shining'); if(!W) return 'no shining';
      const rows=rowsOf(W), info=W; const lab=k=>((info.roles||[]).find(r=>r.key===k)||{}).label||k; const R={};
      rows.forEach(s=>getActorFields(s).forEach(k=>{if(s[k])(R[s[k]]=R[s[k]]||new Set()).add(lab(k))}));
      const n=Object.keys(R).find(x=>R[x].size>1); if(!n) return 'skip';
      const want=rows.filter(s=>getActorFields(s).some(k=>s[k]===n)).length; return [W.id, W.name||W.fullName, n, want]})()""")
    if isinstance(mr, list):
        await open_(mr[1], 'work', mr[0])
        got = await es("""(n=>{toggleSrchActor(n); const on=document.querySelectorAll('.srch-cast .srch-chip.on').length;
          const past=document.querySelector('.srch-sess .srch-past'); if(past&&!past.classList.contains('open')) past.click();
          const c=document.querySelectorAll('#srch-results .srch-sess .srch-row:not(.ml-mine)').length; toggleSrchActor(n); return [on, c]})(%s)""" % json.dumps(mr[2]))
        check('여러 배역 배우 칩: 고르면 그 배우가 나오는 회차가 나옴(배역마다 그리고 X)', isinstance(got, list) and got[0] >= 2 and got[1] > 0, [mr, got])
    else:
        check('여러 배역 배우 칩: 고르면 그 배우가 나오는 회차가 나옴(배역마다 그리고 X)', mr == 'skip', mr)
    # 배우 카드 — 12/3 날짜순 한 목록: 요약 줄(.ml-run)은 있으면 맨 위 하나, 배역 표 이벤트 행 없음, 작품 둘 이상이면 머리에 작품 토글
    await open_(actor, 'actor', actor)
    ac = await es("""(()=>{const s=document.querySelector('.srch-sess'), runs=s?s.querySelectorAll('.ml-run'):[], rows=s?[...s.querySelectorAll(':scope > .srch-row:not(.ml-mine)')]:[];
      const k=rows.map(r=>r.dataset.ds); return [runs.length<=1 && (!runs.length || [...s.children].findIndex(x=>x.classList.contains('ml-run')) < [...s.children].findIndex(x=>x.classList.contains('srch-row'))),
        !document.querySelector('.srch-ev-row'), k.join()===[...k].sort().join()]})()""")
    check('C 배우 카드(목록 모드, 12/3): 날짜순 한 목록·요약 줄은 맨 위 하나, 이벤트 행 없음', ac == [True, True, True], ac)
    await es("setMyCal('cmp')")
    # 그날 상자 예매 줄 — 12/5 바탕 없음(예전 --bg3 회색), ● 예매 표시는 그대로 — 라이트·다크
    bk = await es("""(()=>{const T=_myCalT, x=T.shown.filter(x=>x.s.date>=todayStr)[0]; window._gC=window._gC||getAttended;
      getAttended=()=>{const a={..._gC()}; a[x.s.date]=(a[x.s.date]||[]).concat([{appId:x.w.id,date:x.s.date,time:x.s.time||'',showId:x.s._showId||'',status:'예매'}]); return a};
      _myCalYM=x.s.date.slice(0,7); _myCalSel=x.s.date; renderSearch(); const out=[];
      for(const light of [true,false]){ document.body.classList.toggle('light',light); const r=[...document.querySelectorAll('.mycal .mg-row')].find(r=>r.querySelector('.ml-mark.book')); if(!r){out.push('no row');continue;}
        const cs=getComputedStyle(r); out.push([cs.backgroundColor==='rgba(0, 0, 0, 0)', !r.classList.contains('sh-book'), /예매|관람/.test(r.querySelector('.ml-mark.book').textContent)]); }
      document.body.classList.remove('light'); getAttended=_gC; _myCalSel=null; renderSearch(); return out})()""")
    check('그날 상자 예매 줄 바탕 없음·● 예매 표시는 그대로(12/5, 라이트·다크)', bk == [[True] * 3, [True] * 3], bk)
    await es("localStorage.removeItem(MYCAL_KEY); localStorage.removeItem(MYMINE_KEY); closeSearch()")
    check('페이지 오류 없음 (시안 C 12/1)', not errs, '; '.join(errs)[:200])
    await pg.close()


# 12/1 이벤트 기간 막대 — 작은 달력에서 이벤트가 걸린 주에만 그 주 7칸 바로 뒤 .mc-evw 줄, 안에 .mc-bar.
# 기간 = 보이는 회차를 시간순으로 놓고 그 이벤트가 끊김 없이 이어진 회차 묶음의 첫 날~끝 날. 글자 = 작품 이모지 + evShort(이름),
# 앞 주에서 이어진 막대(.cl)는 글자 없음. 세 줄까지 쌓고 넘치면 .mc-evm '+N'. eventsOf 를 꾸며 넣어(다른 작품·진짜 이벤트는 비움) 본다
async def mcalBars_1201(b):
    pg, errs = await page(b)
    e = pg.evaluate
    async def es(js):
        try: return await e(js)
        except Exception as ex: return 'ERR ' + str(ex).splitlines()[0][:160]
    await e("localStorage.setItem(MYCAL_KEY,'cal'); localStorage.setItem(MYMINE_KEY,'')")
    await e("openSearch()"); await settle(pg, 1500)
    # 한 달에 회차 날이 가장 많은 작품·달
    pick = await es("""async()=>{await ensureCatalog(); let best=null; catalog('all').works.forEach(w=>{const m={}; rowsOf(w).forEach(s=>{if(s.date<todayStr)return; (m[s.date.slice(0,7)]=m[s.date.slice(0,7)]||new Set()).add(s.date)});
        Object.entries(m).forEach(([ym,d])=>{if(!best||d.size>best[2]) best=[w.id,ym,d.size]})}); return best}""")
    W, YM = (pick[0], pick[1]) if isinstance(pick, list) else ('', '')
    # 막대 읽기·주 계산 도구. _EVS[작품 id] = 꾸민 이벤트, 나머지 작품은 이벤트 없음
    await es("""(()=>{window._eB2=eventsOf; window._EVS={}; eventsOf=w=>_EVS[w.id]||[];
      window._bk={
        kids:()=>[...document.querySelectorAll('.mycal .mc-grid > i, .mycal .mc-grid > .mc-day')],
        wk:ds=>Math.floor(_bk.kids().findIndex(k=>k.dataset&&k.dataset.ds===ds)/7),
        days:()=>[...new Set(_myCalT.shown.map(x=>x.s.date).filter(d=>d.startsWith(_myCalYM)))].sort(),
        cell:ds=>document.querySelector(`.mycal .mc-day[data-ds="${ds}"]`),
        set:(wid,evs,ym)=>{_EVS={}; _EVS[wid]=evs; if(ym) _myCalYM=ym; _myCalSel=null; renderSearch(); return _bk.read()},
        read:()=>{const g=document.querySelector('.mycal .mc-grid'); if(!g) return 'no grid'; const kids=[...g.children].filter(k=>!k.matches('em'));
          return [...g.querySelectorAll(':scope > .mc-evw')].map(w=>{const before=kids.slice(0,kids.indexOf(w)).filter(k=>!k.classList.contains('mc-evw')), last=before[before.length-1];
            const R=w.getBoundingClientRect(), more=w.querySelector('.mc-evm');
            return {wk:before.length/7-1, after7:before.length%7===0&&w.previousElementSibling===last, h:Math.round(R.height),
              bars:[...w.querySelectorAll('.mc-bar')].map(b=>{const r=b.getBoundingClientRect(); return {t:b.textContent.trim(), title:b.title, cl:b.classList.contains('cl'), cr:b.classList.contains('cr'),
                l:r.left, r:r.right, top:r.top, bot:r.bottom}}), more:more?more.textContent.trim():null}})},
        edge:ds=>{const c=_bk.cell(ds), r=c.getBoundingClientRect(), n=c.querySelector('.mc-n').getBoundingClientRect(); return {l:r.left, r:r.right, top:r.top, bot:r.bottom, nb:n.bottom}},
      }; return true})()""")
    await es(f"pickSearch('work', {json.dumps(W)}); _myCalYM={json.dumps(YM)}; renderSearch()")
    info = await es("""(()=>{const W=catalog('all').works.find(w=>w.id===_srchSel.key); const ds=_bk.days(); const by={}; ds.forEach(d=>{(by[_bk.wk(d)]=by[_bk.wk(d)]||[]).push(d)});
      return {icon:W.icon||'', by, ds}})()""")
    by = info['by'] if isinstance(info, dict) else {}
    wks = sorted(int(k) for k in by)
    ds = info['ds'] if isinstance(info, dict) else []
    near = lambda a, b2, t=2.5: isinstance(a, (int, float)) and isinstance(b2, (int, float)) and abs(a - b2) <= t
    # 1. 한 주 안 이어진 회차 — 첫 날 칸~끝 날 칸 막대 하나, 이모지 + 줄인 이름 / 3. 이벤트 없는 주엔 .mc-evw 없음 / 4. 위치 / 8. 바탕색
    k1 = next((k for k in wks if len(by[str(k)]) >= 2), None)
    if k1 is not None:
        a, z = by[str(k1)][0], by[str(k1)][-1]
        r1 = await es(f"_bk.set({json.dumps(W)}, [{{name:'시험 막대 위크',startDate:'{a}',endDate:'{z}'}}])")
        ea = await es(f"_bk.edge('{a}')"); ez = await es(f"_bk.edge('{z}')")
        short = await es("evShort('시험 막대 위크')")
        nxt = await es(f"(()=>{{const k=_bk.kids()[({k1}+1)*7]; return k?k.getBoundingClientRect().top:null}})()")
        ok = isinstance(r1, list) and len(r1) == 1 and len(r1[0]['bars']) == 1 and isinstance(ea, dict) and isinstance(ez, dict)
        bar = r1[0]['bars'][0] if ok else {}
        check('막대: 이어진 회차 이벤트 = 첫 날 칸~끝 날 칸 막대 하나, 글자는 작품 이모지 + 줄인 이름(.cl/.cr 없음)',
              ok and near(bar['l'], ea['l'] + 2) and near(bar['r'], ez['r'] - 2) and bar['t'] == f"{info['icon']} {short}".strip()
              and bar['title'] == '시험 막대 위크' and not bar['cl'] and not bar['cr'], [a, z, r1, ea, ez, short])
        check('막대: 이벤트 없는 주에는 .mc-evw 없음(걸린 주 하나뿐)', ok and r1[0]['wk'] == k1, [k1, r1])
        # 12/4 사용자: 막대를 눌러도 날짜가 골라져야 — 손가락 아래 칸의 날짜(첫 날·끝 날 자리 각각)
        tap = []
        for d0, ed in ((a, ea), (z, ez)):
            if ok:
                bb = await (await pg.query_selector('.mycal .mc-bar')).bounding_box()
                await es("_myCalSel=null; renderSearch()")
                bb = await (await pg.query_selector('.mycal .mc-bar')).bounding_box()
                await pg.mouse.click((ed['l'] + ed['r']) / 2, bb['y'] + bb['height'] / 2); await pg.wait_for_timeout(200)
                tap.append(await es("_myCalSel") == d0)
        check('막대: 누르면 손가락 아래 칸 날짜가 골라짐(첫 날·끝 날 자리)', tap == [True, True], [a, z, tap])
        await es("_myCalSel=null; renderSearch()")
        check('막대: 막대 줄은 그 주 7칸 바로 뒤, 숫자 줄 바로 밑(다음 주 칸보다 위)',
              ok and r1[0]['after7'] and ea['nb'] - 1 <= bar['top'] <= ea['bot'] + 4 and (nxt is None or bar['bot'] <= nxt + 1), [bar, ea, nxt])
        bg = await es("""(()=>{const out=[]; for(const light of [true,false]){ document.body.classList.toggle('light',light); const b=document.querySelector('.mycal .mc-bar');
          const p=document.createElement('i'); document.body.appendChild(p); p.style.color='var(--bg3)'; const want=getComputedStyle(p).color; p.remove();
          out.push(!!b && getComputedStyle(b).backgroundColor===want)} document.body.classList.remove('light'); return out})()""")
        check('막대: 바탕 var(--bg3)(라이트·다크)', bg == [True, True], bg)
    else:
        check('막대: 한 주에 회차 날 둘 이상인 주 찾기', False, info)
    # 2. 주를 넘는 이벤트 — 앞 주 막대 .cr(글자 있음, 주 끝까지), 다음 주 막대 .cl(글자 없음, 주 첫 칸부터)
    k2 = next((k for k in wks if str(k + 1) in by), None)
    if k2 is not None:
        a, z = by[str(k2)][-1], by[str(k2 + 1)][0]
        r2 = await es(f"_bk.set({json.dumps(W)}, [{{name:'시험 넘김',startDate:'{a}',endDate:'{z}'}}])")
        ea = await es(f"_bk.edge('{a}')"); ez = await es(f"_bk.edge('{z}')")
        ends = await es(f"(()=>{{const k=_bk.kids(); return [k[{k2}*7+6].getBoundingClientRect().right, k[({k2}+1)*7].getBoundingClientRect().left]}})()")
        ok = isinstance(r2, list) and len(r2) == 2 and all(len(x['bars']) == 1 for x in r2) and isinstance(ends, list)
        b1, b2 = (r2[0]['bars'][0], r2[1]['bars'][0]) if ok else ({}, {})
        check('막대: 주를 넘는 이벤트 = 앞 주 .cr(글자 있음, 주 끝까지)·다음 주 .cl(이름 다시 적음 12/4, 주 첫 칸부터 끝 날까지)',
              ok and [r2[0]['wk'], r2[1]['wk']] == [k2, k2 + 1] and b1['cr'] and not b1['cl'] and '시험 넘김' in b1['t'] and b2['cl'] and not b2['cr'] and b2['t'] == b1['t']
              and near(b1['l'], ea['l'] + 2) and near(b1['r'], ends[0] - 2) and near(b2['l'], ends[1] + 2) and near(b2['r'], ez['r'] - 2), [a, z, r2, ends])
    else:
        check('막대: 회차 있는 이어진 두 주 찾기', False, by)
    # 5. 사이에 이벤트 없는 회차가 끼면 막대 두 개로 끊김 — 같은 이름 이벤트를 첫째·셋째 회차 날에만
    if len(ds) >= 3:
        d1, d2, d3 = ds[0], ds[1], ds[2]
        r5 = await es(f"_bk.set({json.dumps(W)}, [{{name:'시험 끊김',startDate:'{d1}',endDate:'{d1}'}},{{name:'시험 끊김',startDate:'{d3}',endDate:'{d3}'}}])")
        e1 = await es(f"_bk.edge('{d1}')"); e3 = await es(f"_bk.edge('{d3}')")
        bs = sorted([x for w in (r5 if isinstance(r5, list) else []) for x in w['bars']], key=lambda x: (x['top'], x['l']))
        check('막대: 사이에 이벤트 없는 회차가 끼면 막대 두 개로 끊김(각 날 칸만)',
              len(bs) == 2 and near(bs[0]['l'], e1['l'] + 2) and near(bs[0]['r'], e1['r'] - 2) and near(bs[1]['l'], e3['l'] + 2) and near(bs[1]['r'], e3['r'] - 2)
              and all('시험 끊김' in x['t'] for x in bs), [d1, d2, d3, r5])
    else:
        check('막대: 회차 날 셋 이상', False, ds)
    # 6. 넷 이상 겹치면 세 줄 + '+N' / 9. 360px 가로 넘침 없음
    if ds:
        a = ds[0]
        r6 = await es(f"_bk.set({json.dumps(W)}, [1,2,3,4,5].map(i=>({{name:'겹침 '+i,startDate:'{a}',endDate:'{a}'}})))")
        ok = isinstance(r6, list) and len(r6) == 1 and len(r6[0]['bars']) > 0
        tops = sorted(round(x['top'] - r6[0]['bars'][0]['top']) for x in r6[0]['bars']) if ok else []
        check("막대: 다섯 겹치면 세 줄(16px 간격)만 보이고 '+2'", ok and len(r6[0]['bars']) == 3 and r6[0]['more'] == '+2' and tops == [0, 16, 32] and r6[0]['h'] == 48, r6)
        await pg.set_viewport_size({'width': 360, 'height': 800}); await pg.wait_for_timeout(200)
        ovj = """(()=>{const r=document.getElementById('srch-results'), g=document.querySelector('.mycal .mc-grid').getBoundingClientRect();
          return [document.documentElement.scrollWidth<=360, document.body.scrollWidth<=360, r.scrollWidth<=r.clientWidth,
            [...document.querySelectorAll('.mycal .mc-bar')].every(b=>{const x=b.getBoundingClientRect(); return x.left>=g.left-0.5&&x.right<=g.right+0.5})]})()"""
        ov = await es(ovj)
        await es(f"_bk.set({json.dumps(W)}, [{{name:'아주 긴 이벤트 이름 스페셜 커튼콜 데이 하이터치 배웅회',startDate:'{ds[0]}',endDate:'{ds[-1]}'}}])")
        ov2 = await es(ovj)
        check('막대: 360px 가로 넘침 없음(세 줄 쌓기·긴 이름 여러 주), 막대는 달력 폭 안', ov == [True] * 4 and ov2 == [True] * 4, [ov, ov2])
        await pg.set_viewport_size({'width': 390, 'height': 844}); await pg.wait_for_timeout(200)
    # 7. 배우 카드 — 그 배우의 보이는 회차 기준, 글자에 그 작품 이모지
    act = await es("""(()=>{_EVS={}; const acts=new Map(); catalog('all').works.forEach(w=>rowsOf(w).forEach(s=>{if(s.date<todayStr)return; getActorFields(s).forEach(k=>{const n=s[k]; if(!n)return; if(!acts.has(n))acts.set(n,new Set()); acts.get(n).add(w.id)})}));
      const m=[...acts.entries()].find(([n,ws])=>ws.size>1); return m&&m[0]})()""")
    await es(f"pickSearch('actor', {json.dumps(act)})")
    sa = await es("""(()=>{const x=_myCalT.shown.filter(x=>x.s.date>=todayStr).sort((a,b)=>(a.s.date+(a.s.time||'')).localeCompare(b.s.date+(b.s.time||'')))[0]; _myCalYM=x.s.date.slice(0,7); renderSearch();
      const own=[...new Set(_myCalT.shown.filter(y=>y.w.id===x.w.id&&y.s.date.startsWith(_myCalYM)).map(y=>y.s.date))].sort(); const k=_bk.wk(own[0]);
      const same=own.filter(d=>_bk.wk(d)===k); return {wid:x.w.id, icon:x.w.icon||'', a:same[0], z:same[same.length-1]}})()""")
    if isinstance(sa, dict):
        r7 = await es(f"_bk.set({json.dumps(sa['wid'])}, [{{name:'배우 막대',startDate:'{sa['a']}',endDate:'{sa['z']}'}}])")
        ea = await es(f"_bk.edge('{sa['a']}')"); ez = await es(f"_bk.edge('{sa['z']}')")
        ok = isinstance(r7, list) and len(r7) == 1 and len(r7[0]['bars']) == 1 and isinstance(ea, dict) and isinstance(ez, dict)
        bar = r7[0]['bars'][0] if ok else {}
        check('막대: 배우 카드도 같은 막대(그 작품 이모지 + 이름, 첫 날~끝 날)',
              ok and bool(sa['icon']) and bar['t'].startswith(sa['icon']) and '배우 막대' in bar['t'] and near(bar['l'], ea['l'] + 2) and near(bar['r'], ez['r'] - 2), [act, sa, r7])
    else:
        check('막대: 배우 카드도 같은 막대(그 작품 이모지 + 이름, 첫 날~끝 날)', False, [act, sa])
    await es("eventsOf=_eB2; localStorage.removeItem(MYCAL_KEY); localStorage.removeItem(MYMINE_KEY); closeSearch()")
    check('페이지 오류 없음 (이벤트 막대 12/1)', not errs, '; '.join(errs)[:200])
    await pg.close()


# 12/1 '내 일정' 칩 + 알약 [목록 | 달력] — 칩(.mc-mine, 글자는 늘 '내 일정', 켜면 .on·aria-pressed·채운 점)은 보기와 따로 켜고 끄며 MYMINE_KEY('1'|'')에 저장.
# 예전 저장값 MYCAL_KEY 'cmp' 만 있으면 켬. 목록 + 칩: 그날 이 카드 회차 줄 밑에 내 일정 줄(.srch-row.ml-mine, 시각 순·이 카드 회차 기록 빼고·
# 회차 없는 날 것은 안 넣음·기록/공연 내 일정엔 ● 예매 — 12/5 부터 빈 날짜 칸(.ml-d)에, 그날 첫 내 일정 줄 위 점선). 달력 + 칩: 그날 상자 = 회차 줄 → 점선 → 내 일정. 작품 카드에서 기록·내 일정 꾸며 넣기
async def mcalMine_1201(b):
    pg, errs = await page(b)
    e = pg.evaluate
    async def es(js):
        try: return await e(js)
        except Exception as ex: return 'ERR ' + str(ex).splitlines()[0][:160]
    await e("localStorage.removeItem(MYCAL_KEY); localStorage.removeItem(MYMINE_KEY)")
    await e("openSearch()"); await settle(pg, 1500)
    W = await es("""async()=>{await ensureCatalog(); const w=catalog('all').works.find(w=>rowsOf(w).filter(s=>s.date>=todayStr).length>=5); return w&&w.id}""")
    await es(f"pickSearch('work', {json.dumps(W)})")
    # 칩·알약 읽기 — 머리줄(목록: .srch-list-hd / 달력: .mycal .mc-hd) 안 .mc-ctl 에 칩 + 두 칸, 칩이 알약 왼쪽
    ctl = """(()=>{const hd=document.querySelector('.mycal .mc-hd')||document.querySelector('.srch-sess .srch-list-hd'); if(!hd) return 'no hd';
      const c=hd.querySelector('.mc-ctl'), m=c&&c.querySelector('.mc-mine'), g=c&&c.querySelector('.mc-seg'); if(!m||!g) return 'no chip/seg';
      const M=m.getBoundingClientRect(), G=g.getBoundingClientRect(), H=hd.getBoundingClientRect();
      return [hd.classList.contains('mc-hd')?'cal':'list', g.querySelectorAll('button').length, [...g.querySelectorAll('button')].map(x=>x.textContent.trim()).join('|'),
        M.right<=G.left+0.5, Math.abs(M.top+M.height/2-(G.top+G.height/2))<3, G.right<=H.right+0.5, m.textContent.trim(), m.classList.contains('on'), m.getAttribute('aria-pressed')]})()"""
    ov = "(()=>{const r=document.getElementById('srch-results'); return [document.documentElement.scrollWidth<=innerWidth, r.scrollWidth<=r.clientWidth]})()"
    c_list = await es(ctl)
    await es("document.querySelectorAll('.mc-seg button')[1].click()"); c_cal = await es(ctl)
    check("내 일정 칩: 목록·달력 머리줄 둘 다 칩 + 알약 [목록|달력], 칩은 알약 왼쪽·세로 가운데 같음, 꺼지면 '내 일정'",
          c_list == ['list', 2, '목록|달력', True, True, True, '내 일정', False, 'false'] and c_cal == ['cal', 2, '목록|달력', True, True, True, '내 일정', False, 'false'], [c_list, c_cal])
    # 칩 모양(12/1): 테두리·바탕 없음, ::before 8px 둥근 점 — 끄면 빈 점(테두리 --text3)·글자 --text3, 켜면 점 --custom 채움·글자 --text1 (라이트·다크)
    shape = """(()=>{const out=[]; const p=document.createElement('i'); document.body.appendChild(p); const col=c=>{p.style.color='';p.style.color=c;return getComputedStyle(p).color};
      const tr=c=>c==='rgba(0, 0, 0, 0)'||c==='transparent';
      for(const light of [true,false]){ document.body.classList.toggle('light',light);
        for(const on of [false,true]){ localStorage.setItem(MYMINE_KEY,on?'1':''); renderSearch(); const m=document.querySelector('.mc-mine'), cs=getComputedStyle(m), bf=getComputedStyle(m,'::before');
          out.push([m.textContent.trim(), cs.borderTopWidth==='0px'&&tr(cs.backgroundColor), bf.width==='8px'&&bf.height==='8px'&&bf.borderRadius==='50%',
            on ? bf.backgroundColor===col('var(--custom)') : tr(bf.backgroundColor)&&bf.borderTopColor===col('var(--text3)'),
            cs.color===col(on?'var(--text1)':'var(--text3)')]); } }
      p.remove(); document.body.classList.remove('light'); localStorage.setItem(MYMINE_KEY,''); renderSearch(); return out})()"""
    sh = await es(shape)
    check("내 일정 칩 모양: 글자 늘 '내 일정', 테두리·바탕 없음, 8px 점 — 끔 빈 점(--text3)·글자 --text3 / 켬 점 --custom·글자 --text1 (라이트·다크)",
          sh == [['내 일정', True, True, True, True]] * 4, sh)
    await pg.set_viewport_size({'width': 360, 'height': 800}); await pg.wait_for_timeout(200)
    o = [await es(ov)]
    await es("document.querySelector('.mc-mine').click()"); o.append(await es(ov))
    await es("document.querySelectorAll('.mc-seg button')[0].click()"); o.append(await es(ov))
    await es("document.querySelector('.mc-mine').click()"); o.append(await es(ov))
    check('내 일정 칩: 360px 가로 넘침 없음(달력·목록 × 칩 끔·켬)', o == [[True, True]] * 4, o)
    await pg.set_viewport_size({'width': 390, 'height': 844}); await pg.wait_for_timeout(200)
    # 2. 칩 켜고 끄기 — 보기 그대로, 저장(MYMINE_KEY), 다시 그려도·새로 열어도 그대로
    st = "(()=>{const c=document.querySelector('.mc-mine'); return [!!document.querySelector('.mycal'), myCalMode(), c?(c.textContent.trim()+(c.classList.contains('on')&&c.getAttribute('aria-pressed')==='true'?':on':c.getAttribute('aria-pressed')==='false'?':off':':?')):null, localStorage.getItem(MYMINE_KEY)]})()"
    s1 = await es(st)                                                  # 목록·끔
    await es("document.querySelector('.mc-mine').click()"); s2 = await es(st)   # 목록·켬
    await es("renderSearch()"); s3 = await es(st)
    await es("document.querySelectorAll('.mc-seg button')[1].click()"); s4 = await es(st)   # 달력·켬
    await es("document.querySelector('.mc-mine').click()"); s5 = await es(st)   # 달력·끔
    await es("document.querySelector('.mc-mine').click()")
    await pg.reload(); await settle(pg, 2500)
    await es("openSearch()"); await settle(pg, 1200)
    await es(f"(async()=>{{await ensureCatalog(); pickSearch('work', {json.dumps(W)})}})()"); await pg.wait_for_timeout(300)
    s6 = await es(st)                                                  # 새로 열어도 달력·켬
    check('내 일정 칩: 켜고 꺼도 보기 그대로, MYMINE_KEY 저장(\'1\'/\'\'), 다시 그려도·새로 열어도 그대로',
          [s1, s2, s3, s4, s5, s6] == [[False, '', '내 일정:off', ''], [False, '', '내 일정:on', '1'], [False, '', '내 일정:on', '1'],
                                       [True, 'cmp', '내 일정:on', '1'], [True, 'cal', '내 일정:off', ''], [True, 'cmp', '내 일정:on', '1']], [s1, s2, s3, s4, s5, s6])
    # 3. 예전 저장값 — MYMINE_KEY 없이 MYCAL_KEY 'cmp'(또는 '1')면 켬, 'cal'이면 끔
    lg = await es("""(()=>{const out=[]; for(const v of ['cmp','1','cal']){ localStorage.removeItem(MYMINE_KEY); localStorage.setItem(MYCAL_KEY,v); renderSearch();
      const m=document.querySelector('.mc-mine'); out.push([v, myCalMode(), !!m&&m.classList.contains('on'), !!document.querySelector('.mycal.cmp')]);} return out})()""")
    check("내 일정 칩: 예전 저장값(MYMINE_KEY 없음) MYCAL_KEY 'cmp'·'1' → 켬, 'cal' → 끔",
          lg == [['cmp', 'cmp', True, True], ['1', 'cmp', True, True], ['cal', 'cal', False, False]], lg)
    # 4. 목록 + 칩 — 날 A(이 카드 첫 회차 예매 + 다른 작품 예매 00:30 + 🎤 공연 내 일정 12:00 + 🍽️ 기타 23:30), 회차 없는 날 F(📌)
    seed = await es("""(()=>{const W=catalog('all').works.find(w=>w.id===_srchSel.key); const fut=rowsOf(W).filter(s=>s.date>=todayStr).sort((a,b)=>(a.date+(a.time||'')).localeCompare(b.date+(b.time||'')));
      const A=fut[0].date, s0=fut[0], other=catalog('all').works.find(w=>w.id!==W.id);
      let F=null; for(let k=1;k<40&&!F;k++){const d=new Date(A+'T00:00:00'); d.setDate(d.getDate()+k); const ds=d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0'); if(!rowsOf(W).some(s=>s.date===ds)) F=ds;}
      window._gM=window._gM||getAttended; window._cM=window._cM||getCustom;
      getAttended=()=>{const a={..._gM()}; a[A]=[{appId:W.id,date:A,time:s0.time||'',showId:s0._showId||'',status:'예매'},{appId:other.id,date:A,time:'00:30',status:'예매'}]; a[F]=[]; return a};
      getCustom=()=>_cM().filter(e=>![A,F].some(d=>customOn([e],d).length)).concat([{id:987801,date:A,name:'콘서트',time:'12:00',kind:'show',icon:'🎤'},
        {id:987802,date:A,name:'송년회',time:'23:30',kind:'etc',icon:'🍽️'},{id:987803,date:F,name:'병원',time:'10:00',kind:'etc',icon:'📌'}]);
      window._M={A,F,W:W.id,other:other.id,oi:other.icon||'',wi:W.icon||'',n:fut.filter(s=>s.date===A).length};
      localStorage.setItem(MYCAL_KEY,''); localStorage.setItem(MYMINE_KEY,'1'); _myCalSel=null; renderSearch(); return _M})()""")
    rd = """(()=>{const kids=[...document.querySelector('.srch-sess').children].filter(k=>k.matches('.srch-row')); const A=_M.A;
      const iA=kids.map((k,i)=>[k,i]).filter(([k])=>k.dataset.ds===A&&!k.classList.contains('ml-mine')).map(([,i])=>i), last=iA[iA.length-1];
      const mine=[...document.querySelectorAll('.srch-sess .srch-row.ml-mine')], mA=mine.filter(r=>r.dataset.ds===A), first=kids.indexOf(mA[0]);
      const t=r=>r.querySelector('.ml-t').textContent.trim(), mk=r=>(r.querySelector('.ml-d .ml-mk')||{textContent:''}).textContent;
      const sRow=kids[last];
      return {n:mine.length, nA:mA.length, nF:mine.filter(r=>r.dataset.ds===_M.F).length, right_after:mA.length>0&&first===last+1&&mA.every((r,j)=>kids[first+j]===r),
        times:mA.map(t), noW:!mA.some(r=>_M.wi&&r.textContent.includes(_M.wi)), other:mA.filter(r=>r.textContent.includes(_M.oi)).map(mk), etc:mA.filter(r=>r.textContent.includes('🍽️')).map(r=>!!r.querySelector('.ml-mk')),
        show:mA.filter(r=>r.textContent.includes('🎤')).map(mk), bt:mA.map(r=>getComputedStyle(r).borderTopWidth+' '+getComputedStyle(r).borderTopStyle),
        stray:mA.some(r=>r.querySelector(':scope > .ml-mk')), mf:mA.map(r=>r.classList.contains('ml-mf')), grey:!!sRow&&mA.every(r=>getComputedStyle(r.querySelector('.ml-t')).color!==getComputedStyle(sRow.querySelector('.ml-t')).color)}})()"""
    r4 = await es(rd)
    ok = isinstance(r4, dict) and isinstance(seed, dict)
    check('목록 + 내 일정: 그날 회차 줄 바로 밑에 내 일정 줄 시각 순(이 카드 회차 기록 빠짐), 회차 없는 날 일정은 없음',
          ok and r4['nA'] == 3 and r4['right_after'] and r4['times'] == ['00:30', '12:00', '23:30'] and r4['noW'] and r4['nF'] == 0, [seed, r4])
    check('목록 + 내 일정(12/5): 다른 작품 표·공연 내 일정엔 ● 예매가 날짜 칸(.ml-d)에, 기타는 표시 없음, 그날 첫 줄만 점선(dashed)·나머지 선 없음·시각 회색',
          ok and len(r4['other']) == 1 and '예매' in r4['other'][0] and len(r4['show']) == 1 and '예매' in r4['show'][0] and r4['etc'] == [False] and not r4['stray']
          and r4['bt'][0] == '1px dashed' and all(x.startswith('0px') for x in r4['bt'][1:]) and r4['mf'] == [True, False, False] and r4['grey'], r4)
    await es("document.querySelector('.mc-mine').click()")
    off = await es("[document.querySelectorAll('.srch-sess .srch-row.ml-mine').length, document.querySelectorAll('.srch-sess .srch-row').length>0]")
    check('목록 + 내 일정: 칩 끄면 내 일정 줄 사라짐(회차 줄은 그대로)', off == [0, True], off)
    # 5. 달력 + 칩 — 그날 상자: 회차 줄 → 점선(12/5) → 내 일정, 줄 바탕 없음
    od = await es("""(()=>{localStorage.setItem(MYCAL_KEY,'cmp'); localStorage.setItem(MYMINE_KEY,'1'); _myCalYM=_M.A.slice(0,7); _myCalSel=_M.A; renderSearch();
      const box=document.querySelector('.mycal .mg-day'); if(!box) return 'no box';
      const o=[...box.querySelectorAll('.mg-row,.mg-cut')].map(x=>x.classList.contains('mg-cut')?'C':x.classList.contains('mine')?'M':'S').join('');
      return [o, [...box.querySelectorAll('.mg-row.mine .mg-t')].map(x=>x.textContent.trim()).join(','), getComputedStyle(box.querySelector('.mg-cut')).borderTopStyle,
        [...box.querySelectorAll('.mg-row')].every(r=>getComputedStyle(r).backgroundColor==='rgba(0, 0, 0, 0)')]})()""")
    exp = ('S' * seed['n'] if isinstance(seed, dict) else '') + 'CMMM'
    check('달력 + 내 일정: 그날 상자 = 이 카드 회차 줄 → 점선(dashed) → 내 일정 줄(시각 순), .mg-row 바탕 없음', od == [exp, '00:30,12:00,23:30', 'dashed', True], [exp, od])
    # 6. 목록 내 일정 줄 누르기 — 기록(다른 작품)은 회차 창, 내 일정은 내 일정 폼
    tp = await es("""async()=>{localStorage.setItem(MYCAL_KEY,''); _myCalSel=null; renderSearch(); const rows=[...document.querySelectorAll('.srch-sess .srch-row.ml-mine')].filter(r=>r.dataset.ds===_M.A);
      const o=rows.find(r=>r.textContent.includes(_M.oi)), c=rows.find(r=>r.textContent.includes('🍽️')); if(!o||!c) return 'no rows';
      o.click(); await new Promise(r=>setTimeout(r,400)); const ev=document.getElementById('ov-ev').classList.contains('open'); closeEvSheet();
      c.click(); await new Promise(r=>setTimeout(r,600)); const cf=document.getElementById('ov-custom').classList.contains('open'); const nm=(document.getElementById('cf-name')||{}).value; closeCustomForm();
      return [ev, cf, nm]}""")
    check('목록 + 내 일정: 줄 누르면 기록은 회차 창(openEvSess), 내 일정은 내 일정 폼(openCustomForm)', tp == [True, True, '송년회'], tp)
    await es("getAttended=_gM; getCustom=_cM; localStorage.removeItem(MYCAL_KEY); localStorage.removeItem(MYMINE_KEY); closeSearch()")
    check('페이지 오류 없음 (내 일정 칩 12/1)', not errs, '; '.join(errs)[:200])
    await pg.close()


# 작품 탭 접기·펼치기 (12/3) — 기본 '고정'은 그대로, 접기면 첫 줄 ▾ N·둘째 줄 없음, 펼치면 한 줄 옆으로 밀기, 상태 기억, 펼친 줄에서 끌기
async def tabfold1203(b):
    pg, errs = await page(b)
    ev = pg.evaluate
    await ev("""()=>{const mk=i=>({id:'show_tf'+i,name:'가짜탭'+i,icon:'',color:'#888',scheduleUrl:'xtf'+i,appUrl:'',kind:'data',recordsKey:'ktf'+i});
      localStorage.removeItem(HIDDEN_KEY); saveApps([0,1,2,3,4,5,6,7].map(mk)); renderTabs();}""")
    ST = """()=>{const hd=document.querySelector('.header'), t=document.getElementById('tabs-tog'), s=document.getElementById('app-tabs'), heart=document.querySelector('.hbtn-heart');
      const tops=[...s.children].map(x=>Math.round(x.getBoundingClientRect().top));
      return [hd.classList.contains('tabs-wrap'), t.hidden?null:t.textContent, t.getAttribute('aria-expanded'), s.offsetParent?s.getBoundingClientRect().top>=heart.getBoundingClientRect().bottom:null,
        s.offsetParent?new Set(tops).size===1 && s.scrollWidth>s.clientWidth:null, document.documentElement.scrollWidth<=innerWidth]}"""
    a = await ev(ST)
    check('작품 탭 고정(기본): 접기 버튼 없음, 넘치면 둘째 줄 그대로', a == [True, None, 'false', True, True, True], a)
    await ev("setTabFold('fold')")
    a = await ev(ST)
    check('접기·펼치기 접힘: 첫 줄 ▾ 8, 둘째 줄 없음', a == [False, '▾ 8', 'false', None, None, True], a)
    await ev("document.getElementById('tabs-tog').click()")
    a = await ev(ST)
    check('펼침: ▴ 8, 탭은 아이콘 아래 한 줄·옆으로 밀기', a == [True, '▴ 8', 'true', True, True, True], a)
    await pg.reload(); await settle(pg, 1500)
    a = await ev(ST)
    check('다시 열어도 접기·펼치기·펼침 상태 기억', a == [True, '▴ 8', 'true', True, True, True], a)
    # 펼친 줄 끝으로 밀어 둔 채 길게 눌러 끌기 — 순서가 바뀌고 저장된다
    await ev("const s=document.getElementById('app-tabs'); s.scrollLeft=s.scrollWidth")
    box = await ev("""()=>{const r=document.getElementById('btn-show_tf7').getBoundingClientRect(), q=document.getElementById('btn-show_tf6').getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2, q.x+4]}""")
    await pg.mouse.move(box[0], box[1]); await pg.mouse.down(); await pg.wait_for_timeout(600)
    for k in range(1, 11):
        await pg.mouse.move(box[0] + (box[2] - box[0]) * k / 10, box[1]); await pg.wait_for_timeout(30)
    await pg.mouse.up(); await pg.wait_for_timeout(500)
    order = await ev("getApps().map(a=>a.id.slice(7)).join('')")
    check('펼친 줄에서 길게 눌러 끌기로 순서 바꾸기', order == '01234576', order)
    await ev("document.getElementById('tabs-tog').click()")
    a = await ev("[localStorage.getItem(TABS_OPEN_KEY), document.querySelector('.header').classList.contains('tabs-wrap')]")
    check('다시 누르면 접힘(기억)', a == ['0', False], a)
    a = await ev("""()=>{const keep=localStorage.getItem(APPS_KEY); saveApps([]); renderTabs(); const h=document.getElementById('tabs-tog').hidden; localStorage.setItem(APPS_KEY,keep); renderTabs(); return h}""")
    check('탭이 없으면 접기 버튼도 없음', a is True, a)
    a = await ev("""()=>{openSettings(); const on=()=>document.querySelector('#tabfold-row span').textContent+(document.querySelector('#tabfold-seg .fx-sw.on')?'*':'')+':'+document.getElementById('tabfold-row').getAttribute('aria-checked');
      const r=[on()]; document.getElementById('tabfold-row').click(); r.push(on(), document.getElementById('tabs-tog').hidden, localStorage.getItem(TAB_FOLD_KEY));
      r.push(backupKeys().includes(TAB_FOLD_KEY), HUB_KEEP.includes('tab_fold') && HUB_KEEP.includes('tabs_open')); closeSettings(); return r}""")
    check("설정 화면 '작품 탭 접어 두기' 스위치, 누르면 바로 반영·백업 키", a == ['작품 탭 접어 두기*:true', '작품 탭 접어 두기:false', True, 'fixed', True, True], a)
    await ev("localStorage.clear()")
    check('페이지 오류 없음 (작품 탭 접기 12/3)', not errs, '; '.join(errs)[:200])
    await pg.close()


# ── 구역: '이번에 바뀐 점'(0.19) 한 번만 + 📊 버튼 기본 보임 (12/7) ──
# pwkit.seen_whatsnew 를 부르지 않은 새 창에서. 예전 사용자 = HUB_NS 의 hearts/apps/custom/notes·rec_*·extra_records 또는 <작품>_records
async def evSess1207(b):
    # 회차마다 내용이 다른 이벤트: 회차 자세히는 '이 회차: …' + 공통 문장, 날짜 나열 대신 '전체 보기 ›' → 이벤트 창, 닫으면 회차 자세히로 (12/7 V에버 멤버십카드)
    # 데이터: 테스트 사본 shows/wheel2026.json '스페셜 커튼콜 데이' 9회 (12/9 16:00 = M1 안부)
    pg, errs = await page(b)
    ev = pg.evaluate
    await ev("openSearch()"); await settle(pg, 1500)   # 공연 정보는 찾기를 열 때 받는다
    await pg.wait_for_function("catalog('all').works.some(w=>w.id==='show_wheel2026'&&eventsOf(w).length)", timeout=15000)
    await ev("closeSearch()")
    r = await ev("""(()=>{const w=catalog('all').works.find(w=>w.id==='show_wheel2026'); if(!w) return null;
      openEvSess(w.id,'2026-12-09','16:00','','스페셜 커튼콜 데이'); const it=[...document.querySelectorAll('#ov-ev .ev-item')].find(x=>x.textContent.includes('스페셜 커튼콜 데이'));
      return it && [it.querySelector('.ev-item-desc').innerText, it.querySelector('.ev-item-when').innerText]})()""")
    check("회차 자세히: '이 회차: M1 안부' + 공통 문장, '총 9회 · 회차마다 다름 전체 보기 ›'",
          bool(r) and r[0].startswith('이 회차: M1 안부\n') and '커튼콜 종료 후' in r[0] and '안부 (' not in r[0] and r[1].startswith('총 9회 · 회차마다 다름') and '전체 보기' in r[1], r)
    if r:
        await pg.click('#ov-ev .ev-all'); await pg.wait_for_timeout(500)
        g = await ev("[document.querySelectorAll('#ov-ev .ev-sess-note').length, document.querySelector('#ov-ev').innerText.includes('M13 그래도 돼')]")
        await ev("closeEvSheet()"); await pg.wait_for_timeout(500)
        back = await ev("document.getElementById('ov-ev').classList.contains('open') && !!document.querySelector('#ov-ev .ev-all')")
        check("'전체 보기 ›' → 이벤트 창에 회차마다 넘버, 닫으면 회차 자세히로", g[0] >= 2 and g[1] and back, [g, back])
    check('evSess1207 콘솔 에러 없음', not errs, errs)
    await pg.context.close()

async def whatsnew1207(b):
    pg, errs = await page(b, seen=False)
    ev = pg.evaluate
    KEY = "HUB_NS+'seen_whatsnew'"
    is_open = lambda: ev("document.getElementById('ov-whatsnew').classList.contains('open')")
    async def reload(wait=2600):
        await pg.reload(); await settle(pg, 1500); await pg.wait_for_timeout(wait)

    # 새 사용자(빈 저장소): 안 뜨고 바로 본 것으로
    await pg.wait_for_timeout(2600)
    a = [await is_open(), await ev(f"localStorage.getItem({KEY})")]
    await reload(); a.append(await is_open())
    check("새 사용자(빈 저장소)는 '이번에 바뀐 점' 안 뜸, 바로 본 것으로 적음, 다시 열어도 안 뜸", a == [False, '0.19', False], a)

    # 예전 사용자(내 일정 있음, 표시 없음): 한 번 뜸 → ✕ → 다시 열어도 안 뜸
    await ev("localStorage.clear(); localStorage.setItem(CUSTOM_KEY, JSON.stringify([{id:'w1',kind:'show',name:'가상 연극',date:'2026-12-20',time:'19:30'}]))")
    await reload()
    a = [await is_open(), await ev(f"localStorage.getItem({KEY})")]
    a.append(await ev("""(()=>{const sh=document.querySelector('#ov-whatsnew .sheet'), r=sh.getBoundingClientRect();
      return [document.querySelector('#ov-whatsnew .settings-title').textContent, document.querySelectorAll('#ov-whatsnew .wn-list li').length,
        sh.scrollHeight<=sh.clientHeight+1 && r.top>=0, document.documentElement.scrollWidth<=390]})()"""))
    await pg.click('#ov-whatsnew .settings-close'); await pg.wait_for_timeout(300)
    a += [await is_open(), await ev(f"localStorage.getItem({KEY})")]
    await reload(); a.append(await is_open())
    check("예전 사용자(표시 없음)는 한 번 뜸(제목·5줄·390×844 스크롤 없음) → ✕ 로 닫으면 '0.19' 적고 다시 열어도 안 뜸",
          a == [True, None, ['이번에 바뀐 점', 5, True, True], False, '0.19', False], a)

    # 전용 앱 기록만 있는 사람도 예전 사용자 / 확인·바탕·뒤로 모두 본 것으로
    res = []
    for how in ['ok', 'bg', 'back']:
        await ev("localStorage.clear(); localStorage.setItem('ikkisup_records','[]')"); await reload()
        o = await is_open()
        if how == 'ok': await pg.click('#ov-whatsnew .btn-primary')
        elif how == 'bg': await pg.mouse.click(195, 30)
        else: await pg.go_back()
        await pg.wait_for_timeout(400)
        res.append([how, o, await is_open(), await ev(f"localStorage.getItem({KEY})")])
    check("앱 기록만 있어도 뜸, 확인·바탕·뒤로 어느 쪽으로 닫아도 본 것으로", all(r[1:] == [True, False, '0.19'] for r in res), res)

    # 다른 창이 열려 있으면 그 위에 안 뜨고, 닫히면 뜸
    await ev("localStorage.clear(); localStorage.setItem(CUSTOM_KEY,'[]')")
    await pg.reload(); await pg.wait_for_function("typeof openSettings==='function' && typeof scheduleWhatsNew==='function'")
    await ev("openSettings()"); await pg.wait_for_timeout(2600)
    a = [await is_open()]
    await ev("closeSettings()"); await pg.wait_for_timeout(1900)
    a.append(await is_open())
    check("다른 창(설정)이 열려 있으면 안 뜨고, 닫으면 뜸", a == [False, True], a)

    # '사용법 보기' 도 본 것으로 (guide.html 로 넘어감)
    await pg.click('#ov-whatsnew .wn-guide'); await pg.wait_for_load_state(); await pg.wait_for_timeout(300)
    a = [pg.url.endswith('guide.html'), await ev("localStorage.getItem((location.pathname.startsWith('/otk-test/')?'test_hub_':'hub_')+'seen_whatsnew')")]
    await pg.goto(BASE); await settle(pg, 1500); await pg.wait_for_timeout(2600); a.append(await is_open())
    check("'사용법 보기' 누르면 guide.html 로 가고 본 것으로, 돌아와도 안 뜸", a == [True, '0.19', False], a)

    # 라이트·다크 390, 라이트 360 모양 (창 넘침 없음)
    shots = []
    for theme, w in [('light', 390), ('dark', 390), ('light', 360)]:
        await ev(f"localStorage.setItem(THEME_KEY,'{theme}'); localStorage.removeItem({KEY})"); await pg.set_viewport_size({'width': w, 'height': 844})
        await reload()
        shots.append(await ev(f"""(()=>{{const sh=document.querySelector('#ov-whatsnew .sheet'); return [document.getElementById('ov-whatsnew').classList.contains('open'),
          sh.scrollHeight<=sh.clientHeight+1, document.documentElement.scrollWidth<={w}, sh.querySelector('.btn-primary').getBoundingClientRect().right<={w}]}})()"""))
        await pg.screenshot(path=os.path.join(OUT, f'whatsnew_{w}_{theme}.png'))
        await ev("closeWhatsNew()")
    check("라이트·다크 390, 라이트 360: 창 뜸·스크롤 없음·가로 넘침 없음", shots == [[True] * 4] * 3, shots)
    await pg.set_viewport_size({'width': 390, 'height': 844})

    # 📊 버튼: 기본 보임 → 설정에서 끄면 숨김, 다시 열어도 숨김('hide'), 켜면 보임
    await ev("localStorage.clear()"); await reload(600)
    vis = lambda: ev("document.getElementById('stats-btn').offsetParent!==null")
    a = [await vis()]
    await ev("openSettings(); document.getElementById('stats-row').click(); closeSettings()")
    a += [await vis(), await ev("localStorage.getItem(STATS_BTN_KEY)")]
    await reload(600); a.append(await vis())
    await ev("openSettings(); document.getElementById('stats-row').click(); closeSettings()")
    a.append(await vis()); await reload(600); a.append(await vis())
    check("📊 버튼: 기본 보임, 끄면 숨김('hide')·다시 열어도 숨김, 켜면 보임·다시 열어도 보임", a == [True, False, 'hide', False, True, True], a)

    await ev("localStorage.clear()")
    check("페이지 오류 없음 (이번에 바뀐 점 12/7)", not errs, '; '.join(errs)[:200])
    await pg.close()



async def xpcal1212(b):
    # 정보만 작품 탭에도 [내 일정] [목록 | 달력] (12/12 사용자: ♥ 누른 정보만 작품 탭은 목록만 나왔다) — 찾기 카드와 같은 작은 달력·같은 보기 설정
    pg, errs = await page(b, touch=True)   # 폰처럼 손가락으로
    ev = pg.evaluate
    await ev("localStorage.setItem(HUB_NS+'mycal_open','')")
    # 찾기 카드를 먼저 본 뒤 탭으로(12/12 — 찾기가 달력 주인을 가져가 고른 날이 지워지던 길)
    await ev("openSearch()"); await settle(pg, 2000)
    await pg.wait_for_function("catalog('all').works.some(w=>w.id==='show_wheel2026')", timeout=15000)
    await ev("pickSearch('work','show_wheel2026')"); await pg.wait_for_timeout(300)
    await ev("heartWork('show_wheel2026')"); await settle(pg, 3000)
    await pg.wait_for_function("(schedules['show_wheel2026']||[]).length>0", timeout=15000)
    await ev("switchView('show_wheel2026')"); await pg.wait_for_timeout(400)   # 찾기를 연 채 위쪽 탭을 누른 길(찾기 상태가 남는다)
    vis = "sel=>[...document.querySelectorAll('#frame-show_wheel2026 '+sel)].filter(e=>e.offsetParent!==null).length"
    check('정보만 탭(목록): 알약 [목록|달력] 있고 회차 줄 보임', await ev(vis, '.mc-seg') == 1 and await ev(vis, '.srch-row') > 0)
    await ev("[...document.querySelectorAll('#frame-show_wheel2026 .mc-seg button')].find(x=>x.textContent==='달력').click()"); await pg.wait_for_timeout(300)
    got = [await ev(vis, '.mycal'), await ev(vis, '.mc-day.on') > 0, await ev(vis, '.srch-row'), await ev("myCalMode()")]
    check('정보만 탭(달력): 작은 달력·회차 있는 날, 목록 줄 없음, 보기 설정 cal', got[0] == 1 and got[1] and got[2] == 0 and got[3] == 'cal', got)
    # 손가락으로 누른 것처럼(12/12 사용자: 날짜가 안 골라졌다 — 함수 직접 부르기로는 못 잡았다)
    d = await ev("[...document.querySelectorAll('#frame-show_wheel2026 .mc-day.on')].map(x=>x.dataset.ds).find(x=>x>=todayStr)")
    await pg.locator(f'#frame-show_wheel2026 .mc-day[data-ds="{d}"]').tap(); await pg.wait_for_timeout(400)
    got = [await ev("_myCalSel"), await ev(vis, '.mg-day'), await ev(vis, '.mg-row')]
    check('정보만 탭(달력): 날짜 누르면 그날 상자', got[0] == d and got[1] == 1 and got[2] > 0, [d] + got)
    ym = await ev("_myCalYM"); await ev("myCalMove(1)"); await pg.wait_for_timeout(200)
    check('정보만 탭(달력): 다음 달로 넘김', await ev("_myCalYM") != ym)
    await pg.screenshot(path=os.path.join(OUT, 'xpcal1212.png'))
    await ev("myCalMove(-1)"); await pg.wait_for_timeout(200)
    await pg.screenshot(path=os.path.join(OUT, 'xpcal1212_day.png'))
    await ev("[...document.querySelectorAll('#frame-show_wheel2026 .mc-seg button')].find(x=>x.textContent==='목록').click()"); await pg.wait_for_timeout(300)
    check('정보만 탭: 다시 목록', await ev(vis, '.mycal') == 0 and await ev(vis, '.srch-row') > 0)
    await pg.screenshot(path=os.path.join(OUT, 'xpcal1212_list.png'))
    check('정보만 탭: 오류 없음', not errs, errs)
    await pg.context.close()

async def xpcast1231(b):
    # 정보만 작품 탭에도 찾기 작품 카드의 재관람 혜택·배역별 배우 칩(12/31 사용자: '검색했을 때 있던 정보는 다 있어야')
    pg, errs = await page(b, touch=True)
    ev = pg.evaluate; W = 'show_othello2027'
    await ev("localStorage.setItem(HUB_NS+'mycal_open','')")
    await ev("openSearch()"); await settle(pg, 2000)
    await pg.wait_for_function(f"catalog('all').works.some(w=>w.id==='{W}')", timeout=15000)
    await ev(f"pickSearch('work','{W}')"); await pg.wait_for_timeout(300)
    await ev(f"heartWork('{W}')"); await settle(pg, 3000)
    await pg.wait_for_function(f"(schedules['{W}']||[]).length>0", timeout=15000)
    txt = "sel=>{const f=document.querySelector(sel);return {rw:f.querySelector('.srch-rw')?.innerText.replace(/\\s+/g,' ')||'',chips:[...f.querySelectorAll('.srch-chip')].map(x=>x.innerText)}}"
    card = await ev(txt, '.srch-card')
    await ev("closeSearch()"); await ev(f"switchView('{W}')"); await pg.wait_for_timeout(400)
    tab = await ev(txt, f'#frame-{W}')
    check('정보만 탭: 재관람 혜택·배우 칩이 찾기 카드와 같음', tab == card and tab['rw'] and len(tab['chips']) > 3, [card, tab])
    rows = f"[...document.querySelectorAll('#frame-{W} .srch-row')].filter(e=>e.offsetParent!==null).length"
    n0 = await ev(rows); nm = tab['chips'][0]
    want = await ev(f"n=>schedules['{W}'].filter(s=>s.date>=todayStr&&getActorFields(s).some(k=>s[k]===n)).length", nm)
    await pg.locator(f'#frame-{W} .srch-chip').first.tap(); await pg.wait_for_timeout(300)
    n1 = await ev(rows)
    check('정보만 탭(목록): 배우를 누르면 그 배우 회차만', n1 == want and 0 < n1 < n0, [nm, n0, n1, want])
    check('정보만 탭: 고른 배우는 찾기 카드에 번지지 않음', await ev("_srchActors.size") == 0)
    await ev(f"[...document.querySelectorAll('#frame-{W} .mc-seg button')].find(x=>x.textContent==='달력').click()"); await pg.wait_for_timeout(300)
    got = await ev(f"n=>{{const on=[...document.querySelectorAll('#frame-{W} .mc-day.on')].map(x=>x.dataset.ds);const w=new Set(schedules['{W}'].filter(s=>getActorFields(s).some(k=>s[k]===n)).map(s=>s.date));return [on.length,on.every(d=>w.has(d))]}}", nm)
    check('정보만 탭(달력): 그 배우 회차 날만 진하게', got[0] > 0 and got[1], got)
    await pg.screenshot(path=os.path.join(OUT, 'xpcast1231_on.png'))
    await pg.locator(f'#frame-{W} .srch-chip').first.tap(); await pg.wait_for_timeout(300)
    check('정보만 탭: 다시 누르면 전체', await ev(f"xpActors('{W}').size") == 0)
    await pg.screenshot(path=os.path.join(OUT, 'xpcast1231.png'))
    btn = pg.locator(f'#frame-{W} .srch-rw-img')
    if await btn.count():
        await btn.tap(); await pg.wait_for_timeout(500)
        await pg.screenshot(path=os.path.join(OUT, 'xpcast1231_photo.png'))
    check('정보만 탭 배우 칩: 오류 없음', not errs, errs)
    await pg.context.close()

# 구역 순서 = 예전 한 줄로 돌던 순서. run.py 가 이 이름으로 나눠 돌린다(OTK_ONLY / --only)
SECTIONS = [basic, extra, review1129, records1129, daysheet1129, dsrecv1129, form1129, mcal1129, mcal1130, mcalDedup1130,
            mcalShade1130, sheetrec1130, mcalB2D1_1130, mcalSwipe1130, mcalE1_1130, mcalC_1201, mcalBars_1201, mcalMine_1201, whatsnew1207, evSess1207, xpcal1212, xpcast1231]
# tabfold1203 은 예전부터 불리지 않는다(같은 검사가 pw_review1204.py tabfold 에 있다) — 그대로 둔다


async def main():
    pwkit.list_and_exit([f.__name__ for f in SECTIONS])
    only = pwkit.wanted()
    async with async_playwright() as p:
        b = await p.chromium.launch(channel='chrome')
        for f in SECTIONS:
            if only and f.__name__ not in only: continue
            try: await f(b)
            except Exception as ex: check(f'{f.__name__} 실행', False, str(ex).splitlines()[0][:200])
        await b.close()
    print('\nSUMMARY', sum(1 for r in R if r[1]), '/', len(R))


if __name__ == '__main__':
    asyncio.run(main())
