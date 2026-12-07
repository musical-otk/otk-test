# 검사 공용 도구 — pw_*.py 가 같이 쓴다. 혼자 돌려도(python _tests/pw_features.py) run.py 로 돌려도 같다.
#   netcache(ctx): musical-otk.github.io · api.github.com 요청을 하루짜리 로컬 캐시로 돌려준다(page.route).
#                  같은 날 돌리면 같은 데이터 → 결과가 망 상태에 흔들리지 않고, 망이 끊겨도(캐시가 있으면) 돈다.
#                  OTK_LIVE=1 이면 끈다(실제 사이트 그대로).
#   settle(pg, cap_ms): 고정 잠(wait_for_timeout) 대신 — 페이지의 요청이 다 끝나고 잠깐 조용해질 때까지, 길어도 cap_ms.
#   sections(funcs): OTK_ONLY=a,b (또는 명령줄 --only a,b) 로 몇 구역만 돌린다. --list 는 구역 이름만 찍는다.
import os, re, sys, json, time, hashlib, tempfile, asyncio, urllib.parse

import threading, functools
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
WORKSPACE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # 로컬 서버가 여는 폴더 (D:\workspace)


# ── 로컬 서버 ── 여러 갈래(스레드)·연결 이어 쓰기(HTTP/1.1)·대기열 넉넉히.
# python -m http.server(한 갈래·HTTP/1.0)는 허브가 스크립트·JSON 을 한꺼번에 받을 때 연결을 거절해
# 'X is not defined' 나 people.json 못 받음(동명이인 검사 FAIL) 같은 들쭉날쭉한 실패를 냈다.
class Handler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, '.js': 'text/javascript', '.mjs': 'text/javascript',
                      '.json': 'application/json', '.webmanifest': 'application/manifest+json', '.css': 'text/css', '.svg': 'image/svg+xml'}
    protocol_version = 'HTTP/1.1'   # 1.0 은 파일마다 새 연결 → 갈래 여럿이면 윈도우 임시 포트가 바닥나 net::ERR_ADDRESS_IN_USE
    def log_message(self, *a): pass
    def handle(self):
        try: super().handle()
        except (ConnectionError, OSError): pass


class Server(ThreadingHTTPServer):
    request_queue_size = 256   # 기본 5
    daemon_threads = True


def serve(host='127.0.0.1', port=0, root=WORKSPACE):
    srv = Server((host, port), functools.partial(Handler, directory=root))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


# pw_*.py 를 혼자 돌릴 때 OTK_BASE 가 없으면 이 프로세스 안에 서버를 띄운다(8765 서버 없어도 된다)
if not os.environ.get('OTK_BASE') and os.path.basename(sys.argv[0]).startswith('pw_') and '--list' not in sys.argv:
    _srv = serve()
    os.environ['OTK_BASE'] = f'http://127.0.0.1:{_srv.server_address[1]}/otk-test/'
BASE = os.environ.get('OTK_BASE', 'http://127.0.0.1:8765/otk-test/')
# 검사가 만드는 것(스크린샷·다운로드·로그·캐시)은 모두 저장소 밖 — %TEMP%\mudi-tests\ (OTK_TEST_TMP 로 바꿈)
#   <실행시각>\  실행마다 한 폴더(run.py 는 그 안에 구역별), 7일 지난 것은 run.py 가 지운다
#   _netcache\   github 데이터 캐시
TMP = os.environ.get('OTK_TEST_TMP') or os.path.join(tempfile.gettempdir(), 'mudi-tests')
NETCACHE = os.path.join(TMP, '_netcache')
MAX_AGE = float(os.environ.get('OTK_NETCACHE_AGE', 86400))       # 하루
RUN_T0 = float(os.environ.get('OTK_RUN_T0') or time.time())       # run.py 가 한 번 정해 준다 — 한 번 돌리는 동안엔 같은 캐시
LIVE = os.environ.get('OTK_LIVE') == '1'
DEBUG = os.environ.get('OTK_SETTLE_DEBUG') == '1'   # settle 이 얼마나 기다렸나 찍기
NET_RE = re.compile(r'^https://(musical-otk\.github\.io|api\.github\.com)/')
KEEP_HEADERS = ('content-type',)


def _key(url):
    u = urllib.parse.urlsplit(url)
    # github.io 는 정적 파일 — 뒤에 붙은 ?v= 같은 건 내용과 상관없다
    k = u.netloc + u.path + (('?' + u.query) if u.netloc == 'api.github.com' and u.query else '')
    return hashlib.sha1(k.encode()).hexdigest()[:24], k


def _write(path, data):
    tmp = f'{path}.{os.getpid()}.{id(data)}.tmp'
    with open(tmp, 'wb') as f: f.write(data)
    os.replace(tmp, path)


async def _serve(route):
    req = route.request
    if req.method != 'GET':
        return await route.fallback()
    h, k = _key(req.url)
    meta_p, body_p = os.path.join(NETCACHE, h + '.json'), os.path.join(NETCACHE, h + '.bin')
    have = os.path.exists(meta_p) and os.path.exists(body_p)
    fresh = have and os.path.getmtime(meta_p) > RUN_T0 - MAX_AGE
    if not fresh:
        try:
            resp = await route.fetch(timeout=20000)
            body = await resp.body()
            meta = {'url': k, 'status': resp.status, 'at': time.strftime('%Y-%m-%d %H:%M:%S'),
                    'headers': {n: v for n, v in resp.headers.items() if n.lower() in KEEP_HEADERS}}
            old_ok = have and json.loads(open(meta_p, 'rb').read()).get('status') == 200
            if resp.status in (403, 429) and old_ok:   # API 횟수 제한 — 전에 받은 정상 응답을 그대로 쓴다
                os.utime(meta_p)
            elif resp.status < 500:          # 서버 오류는 저장하지 않는다(다음에 다시)
                os.makedirs(NETCACHE, exist_ok=True)
                _write(body_p, body); _write(meta_p, json.dumps(meta, ensure_ascii=False).encode())
                have = True
            else:
                if not have:
                    return await _fulfill(route, resp.status, meta['headers'], body)
        except Exception:
            if not have:
                try: await route.abort('internetdisconnected')
                except Exception: pass
                return
    try:
        meta = json.loads(open(meta_p, 'rb').read()); body = open(body_p, 'rb').read()
    except Exception:
        try: await route.fallback()
        except Exception: pass
        return
    await _fulfill(route, meta['status'], meta.get('headers', {}), body)


async def _fulfill(route, status, headers, body):
    hd = dict(headers); hd['access-control-allow-origin'] = '*'; hd['cache-control'] = 'no-store'
    try: await route.fulfill(status=status, headers=hd, body=body)
    except Exception: pass   # 페이지가 그사이 넘어갔으면 그만


def warm(workers=16):
    """하루 지난 캐시 항목을 한꺼번에 새로 받는다(run.py 가 시작할 때). 갈래마다 따로 받지 않게 — 한 번 돌리는 동안 같은 데이터.
    돌려주는 값: (새로 받은 수, 못 받은 수)"""
    import urllib.request
    from concurrent.futures import ThreadPoolExecutor
    if LIVE or not os.path.isdir(NETCACHE): return 0, 0
    todo = []
    for f in os.listdir(NETCACHE):
        if not f.endswith('.json'): continue
        mp = os.path.join(NETCACHE, f)
        if os.path.getmtime(mp) > RUN_T0 - MAX_AGE: continue
        try: todo.append((mp, json.loads(open(mp, 'rb').read())))
        except Exception: pass
    def one(item):
        mp, meta = item; bp = mp[:-5] + '.bin'
        try:
            req = urllib.request.Request('https://' + meta['url'], headers={'User-Agent': 'mudi-tests'})
            try:
                with urllib.request.urlopen(req, timeout=20) as r: status, body, ct = r.status, r.read(), r.headers.get('content-type')
            except urllib.error.HTTPError as e: status, body, ct = e.code, e.read(), e.headers.get('content-type')
            if status in (403, 429) and meta.get('status') == 200: os.utime(mp); return True
            if status >= 500: return False
            _write(bp, body)
            _write(mp, json.dumps({**meta, 'status': status, 'at': time.strftime('%Y-%m-%d %H:%M:%S'),
                                   'headers': {'content-type': ct} if ct else {}}, ensure_ascii=False).encode())
            return True
        except Exception: return False
    with ThreadPoolExecutor(workers) as ex: res = list(ex.map(one, todo))
    return sum(res), len(res) - sum(res)


# 0.19 '이번에 바뀐 점' 창(hub/settings.js WHATSNEW_ID) — 꾸민 데이터로 시작하는 옛 검사가 이 창에 막히지 않게
# 컨텍스트마다 '이미 봤음'을 미리 적는다. 새 판에서 WHATSNEW_ID 를 바꾸면 여기 값도 같이 바꾼다.
# 이 창 자체를 보는 검사(pw_features.whatsnew1207)는 이걸 부르지 않는다
WHATSNEW_ID = '0.19'
SEEN_WHATSNEW_JS = ("try{for(const k of ['hub_seen_whatsnew','test_hub_seen_whatsnew'])"
                    "if(!localStorage.getItem(k))localStorage.setItem(k,'%s')}catch(e){}" % WHATSNEW_ID)


async def seen_whatsnew(ctx):
    """컨텍스트의 모든 페이지가 열리기 전에 '이번에 바뀐 점'을 본 것으로 적는다(옛 검사용, 명시적으로 부른다)."""
    await ctx.add_init_script(SEEN_WHATSNEW_JS)


async def netcache(ctx):
    """컨텍스트의 github 요청을 로컬 캐시로. 페이지에서 따로 건 route(pg.route)가 먼저다."""
    if LIVE: return
    await ctx.route(NET_RE, _serve)


# ── 기다리기 ──
_TRACK = {}


def track(pg):
    """페이지(와 그 안 iframe)의 진행 중 요청 수를 센다. page() 도우미에서 한 번 부른다."""
    st = {'n': 0, 't': time.monotonic(), 'live': {}}
    _TRACK[id(pg)] = st
    def up(r): st['live'][id(r)] = r.url; st['n'] = len(st['live']); st['t'] = time.monotonic()
    # 응답이 오면 끝으로 친다(가로챈 응답은 requestfinished 가 늦거나 안 올 때가 있다)
    def down(r): st['live'].pop(id(r), None); st['n'] = len(st['live']); st['t'] = time.monotonic()
    def resp(x): down(x.request)
    def nav(f):   # 새 문서로 넘어가면 옛 문서 요청은 버린다(끝 알림이 안 온다)
        if f == pg.main_frame: st['live'].clear(); st['n'] = 0; st['t'] = time.monotonic()
    pg.on('request', up); pg.on('response', resp); pg.on('requestfinished', down); pg.on('requestfailed', down)
    pg.on('framenavigated', nav)
    return st


async def settle(pg, cap_ms=8000, quiet_ms=350, min_ms=200):
    """요청이 0개인 채 quiet_ms 동안 조용하면 끝. 처음 min_ms 는 무조건 기다린다(막 시작한 요청이 잡히게).
    길어도 cap_ms — 원래 고정 잠보다 느려지지 않는다."""
    st = _TRACK.get(id(pg)) or track(pg)
    t0 = time.monotonic(); cap = cap_ms / 1000
    await asyncio.sleep(min(min_ms, cap_ms) / 1000)
    while True:
        now = time.monotonic()
        if now - t0 >= cap:
            if DEBUG: print(f'  [settle] cap {cap_ms}ms, 진행 중 {st["n"]}: {list(st["live"].values())[:3]}', flush=True)
            return
        if st['n'] == 0 and now - st['t'] >= quiet_ms / 1000:
            if DEBUG: print(f'  [settle] {int((now - t0) * 1000)}ms / {cap_ms}', flush=True)
            return
        await asyncio.sleep(0.05)


async def until(pg, js, cap_ms):
    """js 조건이 참이 될 때까지, 길어도 cap_ms(원래 고정 잠 시간). 넘겨도 예외 없이 돌아온다 — 판정은 뒤의 check 가."""
    try: await pg.wait_for_function(js, timeout=cap_ms)
    except Exception: pass


# ── 구역 고르기 ──
def wanted(env='OTK_ONLY'):
    only = os.environ.get(env, '')
    if '--only' in sys.argv:
        i = sys.argv.index('--only'); only = sys.argv[i + 1] if i + 1 < len(sys.argv) else ''
    return [x for x in only.split(',') if x]


def out_dir(default=None):
    """스크린샷·다운로드 폴더. 첫 번째 명령줄 인자(옵션 아닌 것)가 있으면 그것,
    없으면 저장소 밖 %TEMP%/mudi-tests/<실행시각>_<파일>/ . 끝날 때 경로를 한 줄 찍는다."""
    args = [a for i, a in enumerate(sys.argv[1:], 1) if not a.startswith('--') and sys.argv[i - 1] != '--only']
    if args: d = args[0]
    elif default: d = default
    else: d = os.path.join(TMP, time.strftime('%Y%m%d_%H%M%S') + '_' + os.path.splitext(os.path.basename(sys.argv[0]))[0])
    if '--list' not in sys.argv:
        os.makedirs(d, exist_ok=True)
        import atexit; atexit.register(lambda: print('결과 폴더:', os.path.abspath(d), flush=True))
    return d


def list_and_exit(names):
    if '--list' in sys.argv:
        print('\n'.join(names)); sys.exit(0)
