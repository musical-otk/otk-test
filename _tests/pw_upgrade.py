# 0.18.5 → 0.19 올리기 검사 — 실제 사용자가 옛 허브(otk-schedule)로 쌓은 기록·설정·사진이 새 허브(otk-test 의 hub/)에서 그대로 보이고 저장되는가
#  1) 데이터: 옛 허브를 임시 폴더(테스트 사본이 아닌 주소 → 이름공간 hub_)에 띄워 옛 화면 함수로 기록을 만들고,
#     같은 주소의 파일을 새 허브로 바꿔 다시 연다 (서비스 워커·localStorage·IndexedDB 그대로)
#  2) 백업: 옛 허브에서 받은 '사진까지 백업' 파일을 빈 기기의 새 허브에 덮어쓰기·합치기
#  3) 서비스 워커: 옛 sw 가 맡은 채 새 파일로 바뀔 때 섞이지 않는지, 새 sw 로 넘어가는지, 오프라인 다시 열기
#  4) Vercel: vercel.json 규칙을 흉내 낸 서버(맨 위 주소 = 허브)에서 같은 올리기 — hub/*.js·css 가 오는지
# 실행: PYTHONIOENCODING=utf-8 python _tests/pw_upgrade.py
#   UPG_OLD (기본 ../otk-schedule) · UPG_NEW (기본 이 저장소) · UPG_DIR (임시 폴더, 기본 새로 만듦) · UPG_VERCEL (기본 ../mu-di-vercel/vercel.json)
# 실제 저장소는 건드리지 않는다 — 옛·새 파일을 임시 폴더에 복사해 그 폴더만 띄운다. 공연 정보(apps.json·schedule)는 실제 사이트에서 받는다(네트워크 필요)
import sys, os, re, json, shutil, tempfile, threading, asyncio, functools, http.server, socketserver, urllib.parse
from playwright.async_api import async_playwright
import pwkit   # seen_whatsnew

HERE = os.path.dirname(os.path.abspath(__file__))
NEW = os.environ.get('UPG_NEW', os.path.dirname(HERE))
WS = os.path.dirname(NEW)
OLD = os.environ.get('UPG_OLD')
if not OLD:   # 12/7 실제 허브가 0.19 가 됨 — 옛 허브는 0.18.5 커밋(eaf63d3)을 풀어서 쓴다
    import subprocess, io, tarfile
    OLD = os.path.join(tempfile.gettempdir(), 'mudi_old_0185')
    if not os.path.exists(os.path.join(OLD, 'index.html')):
        tar = subprocess.run(['git', '-C', os.path.join(WS, 'otk-schedule'), 'archive', 'eaf63d3'], capture_output=True, check=True).stdout
        tarfile.open(fileobj=io.BytesIO(tar)).extractall(OLD)
VERCEL = os.environ.get('UPG_VERCEL', os.path.join(WS, 'mu-di-vercel', 'vercel.json'))
TMP = os.environ.get('UPG_DIR') or tempfile.mkdtemp(prefix='mudi_upg_')
R = []


def check(name, ok, info=''):
    R.append((name, bool(ok), info)); print(('PASS ' if ok else 'FAIL ') + name + (f'  [{info}]' if info else ''), flush=True)


def note(name, info):
    print(f'NOTE {name}  [{info}]', flush=True)


# ── 허브 파일 복사 ── 허브 폴더에 실리는 것만 (테스트 사본의 apps.json·shows·앱 폴더·_tests 는 빼고)
def hub_files(src):
    out = [f for f in os.listdir(src) if f in ('index.html', 'sw.js', 'manifest.json', 'guide.html') or re.match(r'^(icon|apple-touch-icon)-[\w-]+\.png$', f)]
    return out


def put_hub(src, dst):
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    os.makedirs(dst)
    for f in hub_files(src):
        shutil.copy(os.path.join(src, f), os.path.join(dst, f))   # copy2 아님 — 수정 시각을 새로 (서버 304 판단이 옛 파일로 가지 않게)
    if os.path.isdir(os.path.join(src, 'hub')):
        os.makedirs(os.path.join(dst, 'hub'))
        for f in os.listdir(os.path.join(src, 'hub')):
            if f.endswith(('.js', '.css')):
                shutil.copy(os.path.join(src, 'hub', f), os.path.join(dst, 'hub', f))


# ── 서버 ── GitHub Pages 처럼 max-age=600. mode='vercel' 이면 vercel.json 규칙을 흉내 낸다(목적지 github.io = gh 폴더)
LOG = []


def ptr_regex(src):
    # path-to-regexp 일부: '/:name(re)' '/:name*' '/:name' '/(.*)'
    out, names, i = '', [], 0
    for m in re.finditer(r':(\w+)(\((?:[^()]|\([^()]*\))*\))?(\*)?|\((?:[^()]|\([^()]*\))*\)', src):
        out += re.escape(src[i:m.start()])
        if m.group(0).startswith(':'):
            names.append(m.group(1))
            body = m.group(2)[1:-1] if m.group(2) else ('.*' if m.group(3) else '[^/]+')
            out += f'(?P<{m.group(1)}>{body})'
        else:
            out += m.group(0)
        i = m.end()
    out += re.escape(src[i:])
    return re.compile('^' + out + '$')


def dest_fill(dest, m):
    d = dest
    for k, v in m.groupdict().items():
        d = d.replace(':' + k + '*', v or '').replace(':' + k, v or '')
    for n, v in enumerate(m.groups(), 1):
        d = d.replace(f'${n}', v or '')
    return d


class H(http.server.SimpleHTTPRequestHandler):
    mode = 'gh'; root = ''; vercel = None

    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header('Cache-Control', 'max-age=600')
        super().end_headers()

    def translate_path(self, path):
        return super().translate_path(path)

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path
        if self.mode == 'vercel':
            for r in self.vercel.get('redirects', []):
                m = ptr_regex(r['source']).match(path)
                if m:
                    self.send_response(307); self.send_header('Location', dest_fill(r['destination'], m)); self.end_headers(); return
            for r in self.vercel.get('rewrites', []):
                m = ptr_regex(r['source']).match(path)
                if m:
                    d = dest_fill(r['destination'], m)
                    gh = 'https://musical-otk.github.io'
                    if d.startswith(gh):
                        path = d[len(gh):] or '/'
                        if not path.startswith('/'):
                            path = '/' + path
                    break
            self.path = path
        LOG.append((self.mode, urllib.parse.urlsplit(self.path).path))
        return super().do_GET()


def serve(root, mode='gh', vercel=None):
    h = type('HH', (H,), {'mode': mode, 'vercel': vercel})
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(h, directory=root))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


# ── 페이지에서 쓰는 것 ──
JPG = "(()=>{const c=document.createElement('canvas');c.width=c.height=8;const g=c.getContext('2d');g.fillStyle='#c33';g.fillRect(0,0,8,8);return c.toDataURL('image/jpeg',.8)})()"
LS = "Object.fromEntries(Object.keys(localStorage).sort().map(k=>[k,localStorage.getItem(k)]))"
# 화면이 읽는 내 기록 요약 — 옛·새 허브 같은 함수(getAttended·getCustom·getHearts) 결과에서 둘 다 있는 칸만
ATT = """(()=>{const a=getAttended();return Object.keys(a).sort().flatMap(ds=>a[ds].map(r=>[ds,r.appId,r.time||'',!!r.transferred,!!r.tentative,r.transferTo||''].join('|'))).sort()})()"""
ATT_ALL = """(()=>{const a=getAttended();return Object.keys(a).sort().flatMap(ds=>a[ds].map(r=>[ds,r.appId,r.time||'',!!r.transferred,!!r.tentative,r.transferTo||''].join('|')))})()"""


async def wait_ready(pg, need_preset=None, t=25000):
    js = "typeof getApps==='function' && typeof allPresets==='function'" + (f" && allPresets().some(p=>p.recordsKey==={json.dumps(need_preset)})" if need_preset else '')
    await pg.wait_for_function(js, timeout=t)
    await pg.wait_for_timeout(800)


async def make_old_data(pg):
    """옛 허브(0.18.5) 화면 함수로 기록을 만든다. 고른 회차를 돌려준다"""
    ev = pg.evaluate
    pick = await ev("""async()=>{
      // 정보만 작품 하나(지난 회차 1 + 앞으로 4) · 전용 앱 날골(지난 1 + 앞으로 1)
      // 지난 회차가 있는 작품을 먼저, 없으면 앞으로 4회차만 있어도
      const want = (rows, needPast) => rows && (!needPast || rows.filter(r=>r.date<todayStr).length>=1) && rows.filter(r=>r.date>=todayStr).length>=4;
      // 정보만 작품 목록은 discoverApps(apps.json·GitHub API)가 끝나야 생긴다 — wait_ready 는 내장 프리셋만 보므로
      // 망이 느리면 0개인 채로 골라 '없음'으로 멈췄다(12/5). 생길 때까지 최대 30초
      for (let i=0;i<150 && !allPresets().some(p=>p.kind==='data');i++) await new Promise(r=>setTimeout(r,200));
      const datas = allPresets().filter(p=>p.kind==='data');
      let D=null, DR=null;
      for (const needPast of [true, false]) for (const p of datas.map(p=>p.id)) {
        if (D) break;
        await heartWork(p);
        for (let i=0;i<30 && !(schedules[p]||[]).length;i++) await new Promise(r=>setTimeout(r,200));
        if (want(schedules[p], needPast)) { D=p; DR=schedules[p].slice(); break; }
        await unheartWork(p);
      }
      if (!D) throw new Error('앞으로 4 회차 있는 정보만 작품 없음');
      // 전용 앱 — 지난 회차·앞으로 회차가 둘 다 있는 것 (날골·에버·리플리·이끼숲… 순)
      let N=null, NR=null;
      const apps = allPresets().filter(p=>p.kind!=='data' && p.recordsKey && p.id!==EXTRA_ID);
      const pref = k => { const i=['narcissus_records','ever_records','ripley_records','ikkisup_records'].indexOf(k); return i<0?99:i; };
      apps.sort((a,b)=>pref(a.recordsKey)-pref(b.recordsKey));
      for (const p of apps) {
        await heartWork(p.id);
        for (let i=0;i<40 && !(schedules[p.id]||[]).length;i++) await new Promise(r=>setTimeout(r,250));
        const rows = schedules[p.id]||[];
        if (rows.some(r=>r.date<todayStr) && rows.some(r=>r.date>=todayStr)) { N=p.id; NR=rows.slice(); break; }
        await unheartWork(p.id);
      }
      if (!N) throw new Error('지난·앞으로 회차가 다 있는 전용 앱 없음');
      const NK = recKeyOf(N);
      const fut = DR.filter(r=>r.date>=todayStr), past = DR.filter(r=>r.date<todayStr);
      const nf = NR.filter(r=>r.date>=todayStr), np = NR.filter(r=>r.date<todayStr);
      const s = r => ({date:r.date,time:r.time||'',cast:getActorFields(r).map(k=>r[k]).filter(Boolean)});
      return {D, N, NK, F:fut.slice(0,4).map(s), P:past.length?s(past[past.length-1]):null, NF:s(nf[0]), NP:s(np[np.length-1])};
    }""")
    D, N, F, P, NF, NP = pick['D'], pick['N'], pick['F'], pick['P'], pick['NF'], pick['NP']
    # 정보만 작품 — 옛 기록 창(예매 기록): 좌석·가격·메모+사진 / 양도+받은 사람 / 미정 / 지난 회차 메모
    async def xr(s, zone, num, price, memo, trans='', tent=False, photo=False):
        await ev("""async([D,s,zone,num,price,memo,trans,tent,photo,jpg])=>{
          openExtraRec(s.date,s.time,D,'');
          const $=id=>document.getElementById(id);
          $('xr-zone').value=zone;$('xr-num').value=num;$('xr-price').value=price;$('xr-memo').value=memo;
          $('xr-trans').checked=!!trans;$('xr-trans-to').hidden=!trans;$('xr-trans-to').value=trans;$('xr-tent').checked=tent;
          await _xr.photoLoad; if (photo) _xrPhotos=[jpg];
          await saveExtraRec(); closeOverlays&&closeOverlays();
        }""", [D, s, zone, num, price, memo, trans, tent, photo, await ev(JPG)])
        await pg.wait_for_timeout(150)
    await xr(F[0], 'B', '7', '66000', 'F1 메모', photo=True)
    await xr(F[1], 'C', '3', '55000', '', trans='친구A')
    await xr(F[2], '', '', '', '', tent=True)
    if (P):
        await xr(P, 'A', '1', '', '지난 회차 메모')
    # 📝 회차 메모(기록 없는 회차) — 메모+사진
    await ev("""async([D,s,jpg])=>{await openNoteForm(noteKeyFor(D,s.date,{time:s.time}),'테스트');
      document.getElementById('note-memo-input').value='회차 메모만';_notePendingPhotos=[jpg];await saveNoteForm();}""", [D, F[3], await ev(JPG)])
    # 전용 앱 기록 — 전용 앱이 쓰는 모양 그대로(같은 주소라 허브가 같이 읽는다): 한 회차 세 장(예매·미정·양도) + 지난 회차 별점·감상
    await ev("""([NK,NF,NP])=>{const base={castManual:false,discountType:null,paidDiff:false,rating:0,comment:'',createdAt:'2026-11-01T00:00:00.000Z'};
      localStorage.setItem(NK, JSON.stringify([
        {...base,id:1001,date:NF.date,time:NF.time,seatFloor:'1층',seatZone:'C',seatNumber:7,price:70000,discountType:'재관람 할인',status:'관람',isBooked:true,memo:'첫 장 메모'},
        {...base,id:1002,date:NF.date,time:NF.time,seatFloor:'1층',seatZone:'C',seatNumber:8,price:70000,status:'관람',isBooked:false,memo:'둘째 장 미정'},
        {...base,id:1003,date:NF.date,time:NF.time,seatFloor:'2층',seatZone:'A',seatNumber:1,price:60000,status:'양도',transferTo:'친구B',isBooked:true,memo:''},
        {...base,id:1004,date:NP.date,time:NP.time,seatFloor:'1층',seatZone:'D',seatNumber:12,price:77000,status:'관람',isBooked:true,rating:4,comment:'좋았다',memo:'감상 메모'}]));
      renderCalendar();}""", [pick['NK'], NF, NP])
    # 내 일정 — 공연(좌석·가격·예매처·미정·사진) / 기타(여러 날)
    await ev("""async([ds,ds2,jpg])=>{
      await openCustomForm(ds); const $=id=>document.getElementById(id);
      setCfKind('show'); $('cf-name').value='업그레이드테스트 뮤지컬'; $('cf-time').value='19:30'; $('cf-seat-zone').value='R석 E'; $('cf-seat-num').value='4';
      $('cf-cast').value='홍길동'; $('cf-place').value='어느 극장'; $('cf-price').value='88000'; $('cf-vendor').value='인터파크'; if (typeof setCfState === 'function') setCfState('tent'); else $('cf-tent').checked=true;   // 0.18.5 는 미정 체크칸
      $('cf-comment').value='내 일정 메모'; _customPendingPhotos=[jpg]; await saveCustomEvent();
      await openCustomForm(ds2); setCfKind('etc'); _cfIcon='✈️'; $('cf-name').value='출장'; $('cf-time').value='';
      toggleCfMulti(true); $('cf-end').value=ds2.slice(0,8)+String(+ds2.slice(8)+2).padStart(2,'0'); await saveCustomEvent();
    }""", [F[0]['date'], F[1]['date'], await ev(JPG)])
    # 관심 배우·설정
    actor = NF['cast'][0] if NF['cast'] else None
    await ev("""async([D,N,actor])=>{
      if (actor) await heartActor(actor);
      setVisibility(D,'hide');
      setTheme('light'); setCalView('week'); setCalMode('mine'); setWeekStart('month','sun');
      const f=getFilter(); if (actor) f.offActors=[actor]; saveFilter(f);
      saveRecentQ(['이끼숲','날골']); toggleMyCal();
      localStorage.setItem(HUB_NS+'new_works', JSON.stringify({[N]: Date.now()}));
    }""", [D, N, actor])
    await pg.wait_for_timeout(500)
    return dict(pick, actor=actor)


async def snapshot(pg):
    ev = pg.evaluate
    return {
        'ls': await ev(LS), 'att': await ev(ATT),
        'custom': await ev("getCustom().map(e=>({id:e.id,name:e.name,date:e.date,kind:e.kind||'show',n:(e.photoIds||[]).length}))"),
        'hearts': await ev("getHearts()"),
        'photos': await ev("""(async()=>{const ids=[...Object.values(getNotes()).flatMap(n=>n.photoIds||[]),...getCustom().flatMap(e=>e.photoIds||[])];
            const m=await PhotoDB.getMany(ids);return {ids:ids.length, ok:ids.filter(i=>m[i]).length}})()"""),
    }


async def new_hub_checks(pg, pick, before, label):
    """새 허브가 옛 데이터를 그대로 보이고, 고쳐 저장해도 잃지 않는가"""
    ev = pg.evaluate
    D, N, F, P, NF, NP = pick['D'], pick['N'], pick['F'], pick['P'], pick['NF'], pick['NP']
    after = await snapshot(pg)
    lost = [k for k in before['ls'] if k not in after['ls']]
    changed = [k for k in before['ls'] if k in after['ls'] and before['ls'][k] != after['ls'][k] and not k.endswith(('_schedule', '_events')) and k not in ('hub_snapshot', 'hub_discovered', 'hub_last_diff')]
    check(f'{label}: 옛 localStorage 키가 하나도 안 없어짐', not lost, lost)
    check(f'{label}: 여는 것만으로 기록·설정 값이 안 바뀜', not changed, changed)
    check(f'{label}: 내 기록(getAttended) 같음', after['att'] == before['att'],
          {'옛것만': sorted(set(before['att']) - set(after['att'])), '새것만': sorted(set(after['att']) - set(before['att']))})
    check(f'{label}: 내 일정 같음', after['custom'] == before['custom'])
    check(f'{label}: 관심(작품·배우) 같음', after['hearts'] == before['hearts'])
    check(f'{label}: 사진이 모두 읽힘', after['photos']['ok'] == before['photos']['ok'] == before['photos']['ids'] and before['photos']['ids'] >= 3, after['photos'])
    v = await ev("[document.body.classList.contains('light'), getCalView(), getCalMode(), localStorage.getItem(HUB_NS+'week_start'), !document.getElementById('cal-week').hidden]")
    check(f'{label}: 테마·주간 보기·내 기록 모드·시작 요일 그대로', v == [True, 'week', 'mine', 'sun', True], v)
    check(f'{label}: 숨긴 탭은 숨김', await ev(f"!tabApps().filter(isTabVisible).some(a=>a.id==={json.dumps(D)})"))
    check(f'{label}: 최근 검색어·작은 달력 펼침 이어받음', await ev("getRecentQ().map(x=>x.n).join(',')") == '이끼숲,날골' and await ev("myCalMode()") == 'cmp',
          [await ev("JSON.stringify(getRecentQ())"), await ev("myCalMode()")])
    if pick['actor']:
        check(f'{label}: 꺼 둔 배우 필터 그대로', await ev(f"getFilter().offActors.includes({json.dumps(pick['actor'])})"))
    # 날짜 상세 — 옛 메모·사진(회차 메모)이 보이는가, 여러 장이 표마다 보이는가
    await ev("closeOverlays()")
    await ev(f"openDay({json.dumps(F[0]['date'])})"); await pg.wait_for_timeout(1200)
    det = await ev("document.getElementById('ov-detail').innerText")
    check(f'{label}: 날짜 상세에 옛 기록 창 메모(F1 메모)·사진', 'F1 메모' in det and await ev("document.querySelectorAll('#ov-detail .ds-memo img').length") >= 1, det[:200].replace('\n', ' / '))
    check(f'{label}: 날짜 상세에 내 일정(공연) 보임', '업그레이드테스트 뮤지컬' in det)
    await ev("closeOverlays()")
    await ev(f"openDay({json.dumps(F[3]['date'])})"); await pg.wait_for_timeout(1000)
    check(f'{label}: 기록 없는 회차의 회차 메모·사진 보임', '회차 메모만' in await ev("document.getElementById('ov-detail').innerText"))
    await ev("closeOverlays()")
    await ev(f"openDay({json.dumps(NF['date'])})"); await pg.wait_for_timeout(1000)
    det = await ev("document.getElementById('ov-detail').innerText")
    check(f'{label}: 전용 앱 한 회차 세 장 — 미정·양도(받은 사람)·표 메모가 날짜 상세에', all(x in det for x in ('미정', '양도', '친구B', '첫 장 메모', '둘째 장 미정')), det[:300].replace('\n', ' / '))
    await ev("closeOverlays()")
    # 기록 창 — 옛 허브가 만든 표
    st = await ev("""([D,s])=>{openExtraRec(s.date,s.time,D,'');const $=id=>document.getElementById(id);
      const r={zone:$('xr-zone').value,num:$('xr-num').value,price:$('xr-price').value,st:_xr.st,memo:$('xr-memo').value};closeExtraRec();return r;}""", [D, F[0]])
    check(f'{label}: 옛 표 기록 창 — 좌석·가격·상태', st['zone'] == 'B' and st['num'] == '7' and st['price'] == '66000' and st['st'] == 'book', st)
    if st['memo'] != 'F1 메모':
        note(f'{label}: 옛 기록 창 메모는 기록 창 메모 칸에 안 나옴(회차 메모로만)', st)
    st = await ev("""([D,s])=>{openExtraRec(s.date,s.time,D,'');const r={st:_xr.st,to:document.getElementById('xr-trans-to').value};closeExtraRec();return r;}""", [D, F[1]])
    check(f'{label}: 옛 양도 표 — 양도·받은 사람', st == {'st': 'sold', 'to': '친구A'}, st)
    st = await ev("""([D,s])=>{openExtraRec(s.date,s.time,D,'');const r=_xr.st;closeExtraRec();return r;}""", [D, F[2]])
    check(f'{label}: 옛 미정 표 — 미정', st == 'tent', st)
    # 고치지 않고 저장 — 옛 표 칸·회차 메모·사진이 남는가
    k = await ev(f"recKeyOf({json.dumps(D)})")
    old = await ev(f"JSON.parse(localStorage.getItem({json.dumps(k)})).find(r=>r.date==={json.dumps(F[0]['date'])})")
    await ev("""async([D,s])=>{openExtraRec(s.date,s.time,D,'');await saveExtraRec();closeOverlays();}""", [D, F[0]])
    new = await ev(f"JSON.parse(localStorage.getItem({json.dumps(k)})).find(r=>r.date==={json.dumps(F[0]['date'])})")
    drop = [x for x in old if x not in new or (new[x] != old[x] and x not in ('updatedAt', 'memo'))]
    check(f'{label}: 옛 표를 그대로 저장해도 칸이 안 바뀜', not drop, {'old': old, 'new': new})
    nk = await ev(f"noteKeyFor({json.dumps(D)},{json.dumps(F[0]['date'])},{{time:{json.dumps(F[0]['time'])}}})")
    n = await ev(f"getNotes()[{json.dumps(nk)}]")
    ok = n and n.get('memo') == 'F1 메모' and n.get('photoIds') and await ev(f"PhotoDB.getMany({json.dumps(n['photoIds'])}).then(m=>Object.values(m).filter(Boolean).length)") == len(n['photoIds'])
    check(f'{label}: 저장 뒤에도 회차 메모·사진 남음', ok, n)
    # 전용 앱 표 — 미정 둘째 장을 열어 저장: 앱 칸(별점·할인·감상) 유지
    r = await ev("""async([N,s,NK])=>{openExtraRec(s.date,s.time,N,'',1002);const st=_xr.st,memo=document.getElementById('xr-memo').value;await saveExtraRec();closeOverlays();
      return {st,memo,rec:JSON.parse(localStorage.getItem(NK)).find(r=>r.id===1002)};}""", [N, NF, pick['NK']])
    check(f'{label}: 전용 앱 미정 표 열기 — 미정·표 메모', r['st'] == 'tent' and r['memo'] == '둘째 장 미정', r)
    rec = r['rec']
    check(f'{label}: 전용 앱 표 저장 뒤 isBooked:false·좌석·메모 유지', rec['isBooked'] is False and rec['seatZone'] == 'C' and rec['seatNumber'] == 8 and rec['memo'] == '둘째 장 미정' and rec['seatFloor'] == '1층', rec)
    r = await ev("""async([N,s,NK])=>{openExtraRec(s.date,s.time,N,'',1004);await saveExtraRec();closeOverlays();
      return JSON.parse(localStorage.getItem(NK)).find(r=>r.id===1004);}""", [N, NP, pick['NK']])
    check(f'{label}: 지난 회차 앱 표 저장 — 별점·감상·할인 유지', r['rating'] == 4 and r['comment'] == '좋았다' and r['memo'] == '감상 메모' and r['status'] == '관람', r)
    n_recs = await ev("k=>JSON.parse(localStorage.getItem(k)).length", pick['NK'])
    check(f'{label}: 전용 앱 표 수 그대로(4)', n_recs == 4, n_recs)
    # 내 일정 고쳐 저장 — 사진·미정·좌석 유지
    c = await ev("""async()=>{const e=getCustom().find(e=>e.name==='업그레이드테스트 뮤지컬');await openCustomForm(e.date,e.id);await saveCustomEvent();
      const n=getCustom().find(x=>x.id===e.id);const m=await PhotoDB.getMany(n.photoIds||[]);
      return {tent:!!n.tentative,seat:n.seatZone+' '+n.seatNumber,price:n.price,vendor:n.vendor,photos:(n.photoIds||[]).filter(i=>m[i]).length,icon:n.icon||''}}""")
    check(f'{label}: 옛 내 일정 고쳐 저장 — 미정·좌석·가격·예매처·사진 유지', c['tent'] and c['seat'] == 'R석 E 4' and c['price'] == 88000 and c['vendor'] == '인터파크' and c['photos'] == 1, c)
    e = await ev("getCustom().find(e=>e.name==='출장')")
    check(f'{label}: 기타 내 일정(여러 날·아이콘) 그대로', e and e.get('endDate') and e.get('icon') == '✈️', e)


async def restore(pg, fp, mode):
    ev = pg.evaluate
    await ev("openSettings()"); await pg.wait_for_timeout(300)
    await pg.set_input_files('#restore-file', fp); await pg.wait_for_timeout(600)
    if mode == '덮어쓰기':
        pg.once('dialog', lambda dg: asyncio.ensure_future(dg.accept()))
    await pg.click(f'#set-restore button:has-text("{mode}")')
    await pg.wait_for_timeout(2500)
    await wait_ready(pg)


async def sw_state(pg):
    return await pg.evaluate("""(async()=>{const r=await navigator.serviceWorker.getRegistration();
      return {ctrl:navigator.serviceWorker.controller&&navigator.serviceWorker.controller.scriptURL, active:r&&r.active&&r.active.state,
        waiting:!!(r&&r.waiting), installing:!!(r&&r.installing), caches:await caches.keys()}})()""")


async def wait_sw(pg, cache, t=30):
    # 새 sw 가 깔리고(캐시 생김) 켜질 때까지 — 크롬은 열기 뒤 조금 있다 업데이트를 확인한다
    for _ in range(t * 2):
        try:
            s = await sw_state(pg)
            if cache in s['caches'] and s['active'] == 'activated' and not s['installing'] and not s['waiting']:
                return True
        except Exception:
            pass
        await pg.wait_for_timeout(500)
    return False


def cache_name(d):
    return re.search(r"CACHE_NAME\s*=\s*'([^']+)'", open(os.path.join(d, 'sw.js'), encoding='utf-8-sig').read()).group(1)


async def hub_loaded(pg):
    return await pg.evaluate("""({hubCss:[...document.querySelectorAll('link[rel=stylesheet]')].some(l=>l.href.includes('/hub/')),
      sticky:getComputedStyle(document.querySelector('.header')).position==='sticky',
      code:['init','renderSearch','openSettings','openDay','setMyCal','xrSave'].every(f=>typeof window[f]==='function' || eval('typeof '+f)==='function'),
      cal:document.querySelectorAll('#cal-grid *, #cal-week *').length>20})""")


async def upgrade_run(b, port, base_path, site_dir, label, pick_holder, vercel=False):
    """옛 허브 → 데이터 → 파일 바꾸기 → 새 허브. pick_holder 에 고른 회차·스냅숏·백업 경로를 남긴다"""
    url = f'http://127.0.0.1:{port}{base_path}'
    old_cache, new_cache = cache_name(OLD), cache_name(NEW)
    ctx = await b.new_context(viewport={'width': 390, 'height': 844}, service_workers='allow', accept_downloads=True)
    await pwkit.seen_whatsnew(ctx)   # '이번에 바뀐 점' 창은 본 것으로 (pwkit)
    pg = await ctx.new_page()
    errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.on('dialog', lambda d: asyncio.ensure_future(d.accept()))
    bad = []; pg.on('response', lambda r: bad.append(f'{r.status} {r.url}') if '/hub/' in r.url and r.status >= 400 else None)
    put_hub(OLD, site_dir)
    await pg.goto(url); await wait_ready(pg, 'ikkisup_records')
    await pg.evaluate("navigator.serviceWorker.ready"); await pg.reload(); await wait_ready(pg, 'ikkisup_records')
    s = await sw_state(pg)
    check(f'{label}: 옛 허브({old_cache}) 서비스 워커가 맡음', s['ctrl'] and old_cache in s['caches'], s)
    pick = await make_old_data(pg)
    before = await snapshot(pg)
    check(f'{label}: 옛 허브에서 기록 만들기 오류 없음', not errs, errs[:3])
    if not vercel:
        async with pg.expect_download() as di:
            await pg.evaluate("downloadBackup(true)")
        dl = await di.value
        fp = os.path.join(TMP, 'old_backup_photos.json'); await dl.save_as(fp)
        pick_holder.update(pick=pick, before=before, backup=fp)
    # ── 올리기: 같은 주소의 파일을 새 허브로 ──
    put_hub(NEW, site_dir)
    errs.clear(); LOG.clear()
    await pg.reload()   # 옛 sw 가 맡은 채 첫 열기
    try:
        await wait_ready(pg)
    except Exception as e:
        errs.append('wait_ready: ' + str(e)[:120])
    first = await hub_loaded(pg)
    check(f'{label}: 올린 뒤 첫 열기(옛 sw) — 새 index·hub 코드·CSS 다 실림, 오류 없음', all(first.values()) and not errs, {**first, 'errs': errs[:3], 'hub 실패': bad[:4]})
    ok = await wait_sw(pg, new_cache)
    s = await sw_state(pg)
    check(f'{label}: 새 서비스 워커({new_cache})로 넘어감·옛 캐시 지움', ok and new_cache in s['caches'] and old_cache not in s['caches'], s)
    errs.clear()
    await pg.reload()
    try:
        await wait_ready(pg)
    except Exception as e:
        errs.append('wait_ready: ' + str(e)[:120])
    s = await sw_state(pg)
    check(f'{label}: 다시 열면 새 sw 가 맡음(옛 캐시 없음)', bool(s['ctrl']) and new_cache in s['caches'] and old_cache not in s['caches'] and not s['waiting'], s)
    files = await pg.evaluate("[...document.querySelectorAll('script[src],link[rel=stylesheet]')].map(e=>e.src||e.href).filter(u=>u.includes('/hub/'))")
    cached = await pg.evaluate(f"""async fs=>{{const c=await caches.open({json.dumps(new_cache)});const out=[];for(const f of fs) if(!await c.match(f)) out.push(f);return out;}}""", files)
    check(f'{label}: hub/ 파일 {len(files)}개 모두 새 캐시에', files and not cached, cached)
    if not vercel:
        await new_hub_checks(pg, pick, before, label)
    # 오프라인 다시 열기
    await ctx.set_offline(True)
    errs.clear()
    await pg.reload(); await pg.wait_for_timeout(2500)
    off = await hub_loaded(pg)
    check(f'{label}: 오프라인 다시 열기 — 코드·CSS·달력, 오류 없음', all(off.values()) and not errs, {**off, 'errs': errs[:3]})
    if not vercel:
        att = await pg.evaluate(ATT)
        check(f'{label}: 오프라인에서도 내 기록 그대로', len(att) == len(before['att']), len(att))
    await ctx.set_offline(False)
    await ctx.close()


async def main():
    print('임시 폴더', TMP, flush=True)
    holder = {}
    async with async_playwright() as p:
        b = await p.chromium.launch(channel='chrome')
        # ── 1·3: github.io 처럼 /otk-schedule/ 아래 ──
        gh_root = os.path.join(TMP, 'gh'); os.makedirs(gh_root, exist_ok=True)
        srv, port = serve(gh_root)
        await upgrade_run(b, port, '/otk-schedule/', os.path.join(gh_root, 'otk-schedule'), 'github.io', holder)

        # ── 2: 옛 백업 → 빈 기기 새 허브 ──
        fp, before = holder['backup'], holder['before']
        bak = json.load(open(fp, encoding='utf-8'))
        ctx = await b.new_context(viewport={'width': 390, 'height': 844}, accept_downloads=True)
        await pwkit.seen_whatsnew(ctx)   # '이번에 바뀐 점' 창은 본 것으로 (pwkit)
        pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(f'http://127.0.0.1:{port}/otk-schedule/'); await wait_ready(pg)
        await restore(pg, fp, '덮어쓰기')
        ls = await pg.evaluate(LS)
        want = {('hub_' + k): v for k, v in bak['hub'].items() if k not in ('snapshot', 'last_diff', 'discovered', 'undo_restore', 'device')}
        want.update(bak['apps'])
        diff = [k for k, v in want.items() if k not in ls or (ls[k] != v and not k.endswith(('notes', 'custom')))]
        check('백업: 옛 백업 덮어쓰기 — 모든 키가 같은 값으로', not diff, diff)
        att = await pg.evaluate(ATT)
        check('백업: 내 기록 같음', att == before['att'], {'옛것만': sorted(set(before['att']) - set(att)), '새것만': sorted(set(att) - set(before['att']))})
        ph = await pg.evaluate("""(async()=>{const ids=[...Object.values(getNotes()).flatMap(n=>n.photoIds||[]),...getCustom().flatMap(e=>e.photoIds||[])];
            const m=await PhotoDB.getMany(ids);return {ids:ids.length, ok:ids.filter(i=>m[i]).length}})()""")
        check('백업: 사진 모두 복원', ph['ids'] == before['photos']['ids'] and ph['ok'] == ph['ids'], ph)
        check('백업: 관심·내 일정 같음', await pg.evaluate("getHearts()") == before['hearts'] and
              await pg.evaluate("getCustom().map(e=>({id:e.id,name:e.name,date:e.date,kind:e.kind||'show',n:(e.photoIds||[]).length}))") == before['custom'])
        check('백업: 복원 중 오류 없음', not errs, errs[:3])
        await ctx.close()
        # 합치기 — 이 기기에 같은 회차 표가 이미 한 장 있을 때 백업의 다른 장들
        ctx = await b.new_context(viewport={'width': 390, 'height': 844})
        await pwkit.seen_whatsnew(ctx)   # '이번에 바뀐 점' 창은 본 것으로 (pwkit)
        pg = await ctx.new_page(); pg.on('dialog', lambda d: asyncio.ensure_future(d.accept()))
        await pg.goto(f'http://127.0.0.1:{port}/otk-schedule/'); await wait_ready(pg)
        NK = holder['pick']['NK']; nrec = json.loads(bak['apps'][NK])
        await pg.evaluate("([k,r])=>localStorage.setItem(k, JSON.stringify([r]))", [NK, nrec[0]])
        await restore(pg, fp, '합치기')
        ids = await pg.evaluate("k=>JSON.parse(localStorage.getItem(k)).map(r=>r.id)", NK)
        check('백업 합치기: 같은 회차의 다른 표(여러 장)도 들어옴', sorted(ids) == sorted(r['id'] for r in nrec), ids)
        await ctx.close()
        srv.shutdown()

        # ── 4: Vercel (맨 위 주소 = 허브, vercel.json 규칙) ──
        for name, vj in (('vercel(지금 vercel.json)', json.load(open(VERCEL, encoding='utf-8'))), ('vercel(hub 규칙 넣은 안)', None)):
            if vj is None:
                vj = json.load(open(VERCEL, encoding='utf-8'))
                vj['rewrites'].insert(2, {'source': '/hub/:path*', 'destination': 'https://musical-otk.github.io/otk-schedule/hub/:path*'})
            root = os.path.join(TMP, 'vc_' + str(len(R))); os.makedirs(root, exist_ok=True)
            srv, vport = serve(root, 'vercel', vj)
            await upgrade_run(b, vport, '/', os.path.join(root, 'otk-schedule'), name, {}, vercel=True)
            srv.shutdown()
        await b.close()
    n = sum(ok for _, ok, _ in R); print(f'SUMMARY {n} / {len(R)}')
    sys.exit(0 if n == len(R) else 1)


asyncio.run(main())
