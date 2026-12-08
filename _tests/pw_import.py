# mu:di 허브 — 다른 앱 기록(CSV) 가져오기 검사. 실행: python _tests/pw_import.py <스크린샷 폴더>
# 샘플은 가짜 데이터(_tests/import_sample.csv) — 실제 기록 파일은 개인 정보라 저장소에 넣지 않는다.
# 이끼숲 앱 src(D:\workspace\ikkisup2026)를 같은 로컬 서버에서 열어 앱 쪽 기록도 본다.
import asyncio, json, os, sys
from playwright.async_api import async_playwright
import pwkit
from pwkit import settle   # 고정 잠 대신: 요청이 다 끝나고 조용해질 때까지(길어도 원래 시간)
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = pwkit.out_dir()   # 인자 없으면 %TEMP%\mudi-tests\<시각>_<파일>\ (저장소 밖)
CSV = os.path.join(HERE, 'import_sample.csv')
BASE = os.environ.get('OTK_BASE', 'http://127.0.0.1:8765/otk-test/')  # 워크트리 검사: OTK_BASE=http://127.0.0.1:8765/<폴더>/
R = []
def check(n, ok, info=''):
    R.append(ok); print(('PASS ' if ok else 'FAIL ') + n + (f'  [{info}]' if info else ''))


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(channel='chrome')
        ctx = await b.new_context(viewport={'width': 390, 'height': 900})
        await pwkit.netcache(ctx)   # github 데이터는 하루짜리 로컬 캐시에서
        await pwkit.seen_whatsnew(ctx)   # '이번에 바뀐 점' 창은 본 것으로 (pwkit)
        pg = await ctx.new_page(); pwkit.track(pg)
        errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.on('dialog', lambda d: asyncio.ensure_future(d.accept()))
        ev = pg.evaluate
        await pg.goto(BASE); await settle(pg, 1000)
        await ev("localStorage.clear()"); await pg.reload(); await settle(pg, 4000)
        await ev("openSettings()"); await pg.wait_for_timeout(300)
        await pg.set_input_files('#import-file', CSV); await settle(pg, 6000)
        check('기본 기간은 올해부터', await ev("_imp.range") == 'year')
        await ev("_imp.range='all';renderImport()"); await pg.wait_for_timeout(300)
        await (await pg.query_selector('#set-import')).screenshot(path=os.path.join(OUT, 'import_preview.png'))
        plan = await ev("impPlan().list.map(x=>[x.r['제목'],x.ds,x.kind,x.state,x.w?x.w.id:''])")
        m = [x for x in plan if x[2] == 'match']
        check('빈 줄 3개는 넣지 않음', await ev("impPlan().empty") == 3)
        check('이끼숲·소크라테스·사춘기는 회차에 맞춤', {'이끼숲', '소크라테스 패러독스', '뮤지컬 〈사춘기〉'} <= {x[0] for x in m}, m)
        check('같은 작품 다른 시즌(곤 투모로우 2016·2023)은 공연 일정', all(x[2] == 'show' for x in plan if x[0] == '곤 투모로우'))
        check('띄어쓰기 다른 제목도 작품 인식(여신님이 보고계셔)', any(x[0] == '여신님이 보고계셔' and x[4] for x in plan))
        check('좌석표 있는 전용 앱(V에버애프터)도 회차에 맞춤', any(x[0] == 'V 에버 애프터' and x[2] == 'match' for x in plan), [x for x in plan if x[0] == 'V 에버 애프터'])
        await ev("_imp.range='year';renderImport()")
        check('올해부터 고르면 지난해 줄은 기간 밖', await ev("impPlan().out") > 0)
        await ev("_imp.range='all';renderImport()")
        await pg.click('#set-import .rs-btns .pri'); await pg.wait_for_timeout(5000)
        ik = await ev("JSON.parse(localStorage.getItem('ikkisup_records')||'[]')")
        check('이끼숲 앱 기록에 들어감(좌석·가격·메모·캐스팅)', any(r['date'] == '2026-12-09' and r.get('seatZone') == 'A' and r.get('seatNumber') == 16
                                                    and r.get('price') == 45000 and '두 번째 관람' in r.get('memo', '') and r.get('marco') for r in ik))
        check('앱에 없는 자리(1층 B구역 2열 7번)는 좌석 칸을 비우고 메모에 원문', any(r.get('seatZone') is None and '1층 B구역 2열 7번' in r.get('memo', '') for r in ik), [(r.get('seatFloor'), r.get('seatZone'), r.get('memo')) for r in ik])
        check('층을 안 적어도 열로 층을 채움(A열 → 1층)', any(r['date'] == '2026-12-09' and r.get('seatFloor') == '1층' for r in ik))
        got = await ev("""(async()=>{await ensureCatalog();await loadSeatPlans();const P=id=>_seatPlans[id], S=(t,id)=>{const a=impAppSeat(impSeat(t),P(id));return [a.seatFloor,a.seatZone,a.seatNumber,!!a.bad]};
          const id=n=>catalog('all').works.find(w=>(w.fullName||w.name).includes(n)).id;
          return [S('C열 7번',id('나르치스')), S('P열 3번',id('나르치스')), S('C열 7번',id('에버')), S('2층 C열 7번',id('에버')), S('C열 7번',id('리플리')), S('Z열 7번',id('리플리')), S('C열 99번',id('리플리')),
            S('B구역 3열 5번',id('샤이닝')), S('C열 7번',id('샤이닝'))]})()""")
        check('앱마다 좌석: 날골 열→층 · 에버 겹치는 열은 층 비움 · 한 층 앱은 1층 · 없는 열·번호는 메모 · 샤이닝은 구역',
              got == [['1층', 'C', 7, False], ['2층', 'P', 3, False], [None, 'C', 7, False], ['2층', 'C', 7, False], ['1층', 'C', 7, False], [None, None, None, True], [None, None, None, True],
                      ['B구역', '3', 5, False], [None, None, None, True]], got)
        so = await ev("extraRecords(recKeyOf('show_socrates2026'))")
        # 메모는 그 표의 표 메모 (11/29 — 예전엔 회차 메모 notes)
        check('정보만 작품(소크라테스) 예매 기록 + 표 메모', any(r['date'] == '2026-11-28' and r.get('seatZone') == 'D' and r.get('seatNumber') == 12 and '친구 양도' in r.get('memo', '') for r in so)
              and '친구 양도' not in json.dumps(await ev("getNotes()"), ensure_ascii=False), so)
        check('예매만으로는 ♥ 안 누름', not await ev("getHearts().works.includes('show_socrates2026')"))
        cu = await ev("getCustom()")
        g = next((c for c in cu if c['name'] == '가상의 연극'), {})
        check('없는 작품은 🎭 공연 일정(좌석·여러 줄 메모)', g.get('kind') == 'show' and g.get('seatZone') == 'B' and '여러 줄 메모도' in g.get('comment', ''), g)
        check('못 읽는 좌석은 메모에 원문', any(c['name'] == '없는 뮤지컬' and '비지정 3열 중앙' in c.get('comment', '') for c in cu))
        # 다시 가져오기
        await ev("openSettings()"); await pg.set_input_files('#import-file', CSV); await settle(pg, 6000)
        await ev("_imp.range='all';renderImport()")
        st = await ev("(()=>{const L=impPlan().list;return {nw:L.filter(x=>x.state==='new').length, again:L.filter(x=>x.state==='again').length}})()")
        check('같은 파일 다시 가져오면 새로 넣을 것 0', st['nw'] == 0 and st['again'] > 0, st)
        await ev("saveCustom(getCustom().filter(c=>c.name!=='가상의 연극'))")
        await ev("_imp.take.again=false;applyImport()"); await pg.wait_for_timeout(500)
        check('지운 것은 저절로 안 살아남', not await ev("getCustom().some(c=>c.name==='가상의 연극')"))
        check('가져오기 되돌리기 보관', await ev("!!localStorage.getItem(UNDO_KEY)"))
        # 직접 넣어 둔 같은 회차는 '이미 기록 있음'
        await ev("localStorage.removeItem(IMPORT_KEY)")
        await ev("_imp.range='all';renderImport()")
        check('직접 입력과 같은 회차는 이미 기록 있음', await ev("impPlan().list.filter(x=>x.state==='have').length") > 0)
        await ev("saveCustom(getCustom().concat([{id:1,kind:'show',date:'2021-10-03',time:'19:00',name:'없는 뮤지컬',color:'#888',photoIds:[]}]))")
        check('내 일정에 같은 날·시간·이름이 있으면 건너뜀', await ev("impPlan().list.find(x=>x.r['제목']==='없는 뮤지컬').state") == 'have')
        await ev("saveCustom(getCustom().concat([{id:2,kind:'show',date:'2025-05-25',time:'14:00',name:'가상콘서트',color:'#888',photoIds:[]},{id:3,kind:'show',date:'2018-05-07',time:'14:00',name:'가상의 연극!',color:'#888',photoIds:[]}]))")
        check('띄어쓰기만 다르면 같은 이름(가상 콘서트=가상콘서트)', await ev("impPlan().list.find(x=>x.r['제목']==='가상 콘서트').state") == 'have')
        check('띄어쓰기 말고 다르면 다른 이름(가상의 연극≠가상의 연극!)', await ev("impPlan().list.find(x=>x.r['제목']==='가상의 연극').state") != 'have')
        await ev("saveCustom(getCustom().filter(e=>!(e.date==='2016-08-13')).concat([{id:4,kind:'show',date:'2016-08-13',time:'19:00',name:'곤 투모로우',color:'#888',photoIds:[]}]))")
        check('같은 날 같은 이름이라도 시간이 다르면(낮·밤) 다른 공연', await ev("impPlan().list.find(x=>x.r['제목']==='곤 투모로우'&&x.ds==='2016-08-13').state") != 'have')
        # 이끼숲 앱을 직접 열어 본다 (같은 주소라 같은 저장소)
        ap = await ctx.new_page(); aerr = []; ap.on('pageerror', lambda e: aerr.append(str(e)))
        await ap.goto(BASE.split('/otk-test/')[0] + '/ikkisup2026/'); await ap.wait_for_timeout(3000)   # 허브와 같은 서버(run.py 는 다른 포트일 수 있다)
        check('이끼숲 앱이 오류 없이 열림', not aerr, '; '.join(aerr)[:200])
        check('이끼숲 앱 화면에 가져온 좌석', 'A열 16번' in await ap.evaluate("document.body.innerText"))
        await ap.screenshot(path=os.path.join(OUT, 'ikkisup_after_import.png'))
        await ap.close()
        # ── 빈 좌석·가격 채우기 (12/8) ── 좌석 없이 적어 둔 표에 붙여넣은 좌석·가격을 채운다. 상태·메모는 그대로
        await ev("localStorage.clear()"); await pg.reload(); await settle(pg, 3000)
        setup = await ev("""async()=>{await ensureCatalog();await loadSeatPlans();
          await addPresetById('show_hatshepsut2026',true);await addPresetById('app_ikkisup',true);
          const w=catalog('all').works.find(x=>x.id==='show_hatshepsut2026'), S=rowsOf(w).slice().sort((a,b)=>(a.date+a.time).localeCompare(b.date+b.time)).slice(0,3);
          const a=getApps().find(x=>x.id==='app_ikkisup'), R=(await fetch(a.scheduleUrl).then(r=>r.json()))[0];
          localStorage.setItem(recKeyOf('show_hatshepsut2026'),JSON.stringify([
            {id:'a',date:S[0].date,time:S[0].time,status:'양도',transferTo:'친구',memo:'원래 메모'},
            {id:'b',date:S[1].date,time:S[1].time,status:'',seatZone:'C',seatNumber:5,price:50000,memo:'있는 좌석'},
            {id:'c',date:S[2].date,time:S[2].time,status:'',tentative:true}]));
          localStorage.setItem('ikkisup_records',JSON.stringify([{id:'e1',date:R.date,time:R.time,isBooked:false,status:'관람',memo:'앱 메모',seatFloor:null,seatZone:null,seatNumber:null,price:null,rating:3}]));
          const row=(n,s,seat,price)=>({name:n,date:s.date,time:s.time,seat,price});
          return JSON.stringify([row('하트셉수트',S[0],'B열 3번',66000),row('하트셉수트',S[1],'C열 5번',70000),
            row('하트셉수트',S[2],'D열 1번',55000),row('하트셉수트',S[2],'D열 2번',55000),row('이끼숲',R,'A16',45000)])}""")
        got = await ev("""async(txt)=>{openSettings();openPaste();document.getElementById('paste-text').value=txt;await readPaste();
          const L=impPlan().list.map(x=>[x.r['좌석'],x.state,x.kind]);const box=document.getElementById('set-import');
          const line=[...box.querySelectorAll('.imp-row')].map(e=>[e.innerText.replace(/\\s+/g,' ').trim(),e.querySelector('input').checked]);
          const tags=[...box.querySelectorAll('.imp-item')].map(e=>[e.querySelector('.imp-item-tag').textContent,e.classList.contains('off'),!!e.querySelector('input')]);
          return [L,line,tags,box.querySelector('.imp-note:last-of-type')?.innerText||'']}""", setup)
        check('빈 좌석 표 → 좌석 채움 · 같은 좌석 표 → 이미 있음 · 2줄에 빈 표 1장 → 채움+새 표 · 전용 앱도 채움',
              got[0] == [['B열 3번', 'fill', 'match'], ['C열 5번', 'have', 'match'], ['D열 1번', 'fill', 'match'], ['D열 2번', 'new', 'match'], ['A16', 'fill', 'match']], got[0])
        check("'빈 좌석·가격 채우기 3' 줄이 예매 기록과 공연 일정 사이에 켜져 있음",
              [x[0] for x in got[1]][:3] == ['mu:di 회차에 예매 기록으로 1', '빈 좌석·가격 채우기 3', '🎭 공연 일정으로 (다른 시즌·없는 작품) 0'] and got[1][1][1] is True, got[1])
        check("목록에 '좌석 채움' 3줄(회색 아님·체크 있음), 이미 있음 1", sorted(t for t in got[2] if t[0] == '좌석 채움') == [['좌석 채움', False, True]] * 3
              and sum(1 for t in got[2] if t[0] == '이미 있음') == 1, got[2])
        await (await pg.query_selector('#set-import')).screenshot(path=os.path.join(OUT, 'import_fill.png'))
        await ev("applyImport()"); await pg.wait_for_timeout(400)
        res = await ev("""[extraRecords(recKeyOf('show_hatshepsut2026')), JSON.parse(localStorage.getItem('ikkisup_records')), Object.keys(jget(IMPORT_KEY,{})).length]""")
        hs, ik, nled = res[0], res[1], res[2]
        a = next((r for r in hs if r.get('id') == 'a'), {}); b2 = next((r for r in hs if r.get('id') == 'b'), {}); c = next((r for r in hs if r.get('id') == 'c'), {})
        check('채운 표: 좌석·가격만 들어가고 양도·받은 사람·메모 그대로', [a.get('seatZone'), a.get('seatNumber'), a.get('price'), a.get('status'), a.get('transferTo'), a.get('memo')] == ['B', 3, 66000, '양도', '친구', '원래 메모'], a)
        check('좌석 있던 표는 손대지 않음', [b2.get('seatZone'), b2.get('seatNumber'), b2.get('price'), b2.get('memo'), 'updatedAt' in b2] == ['C', 5, 50000, '있는 좌석', False], b2)
        check('같은 회차 2줄 + 빈 표 1장 → 그 표 채움(미정 그대로) + 새 표 1장', c.get('seatZone') == 'D' and c.get('seatNumber') == 1 and c.get('tentative') is True and len(hs) == 4
              and any(r.get('seatZone') == 'D' and r.get('seatNumber') == 2 and r.get('id') not in ('a', 'b', 'c') for r in hs), hs)
        e1 = (ik or [{}])[0]
        check('전용 앱(이끼숲) 기록에 채움 — 층·열·번·가격, 미정·메모·별점·id 그대로', len(ik) == 1 and [e1.get('id'), e1.get('seatFloor'), e1.get('seatZone'), e1.get('seatNumber'), e1.get('price'), e1.get('isBooked'), e1.get('memo'), e1.get('rating')]
              == ['e1', '1층', 'A', 16, 45000, False, '앱 메모', 3], ik)
        check('채운 줄도 가져온 기록(장부)에 남음(같은 회차 두 줄은 열쇠 하나)', nled == 3, nled)
        await pg.wait_for_timeout(1500); await pg.wait_for_load_state(); await settle(pg, 2500)   # 넣은 뒤 새로 고침
        got = await ev("""async(txt)=>{openSettings();openPaste();document.getElementById('paste-text').value=txt;await readPaste();
          return [impPlan().list.map(x=>x.state), [...document.querySelectorAll('#set-import .imp-item-tag')].map(e=>e.textContent)]}""", setup)
        check("다시 붙이면 채운 줄은 '예전에 넣음', 채울 것 없음", got[0] == ['again', 'have', 'again', 'again', 'again'] and got[1].count('예전에 넣음') == 4, got)
        await ev("localStorage.clear()")
        check('허브 페이지 오류 없음', not errs, '; '.join(errs)[:200])
        print('\nSUMMARY', sum(R), '/', len(R))
        await b.close()
asyncio.run(main())
