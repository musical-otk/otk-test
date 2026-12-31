# mu:di 허브 검사를 한 번에 돌린다 — 설명은 _tests/README.md '빠르게 돌리기'.
#   python _tests/run.py quick          바뀐 파일(git diff HEAD + 새 파일)에 걸린 구역만
#   python _tests/run.py all            전부(release 묶음 빼고), 여러 갈래로 나눠 동시에
#   python _tests/run.py release        all + pw_upgrade(옛 허브 올리기 — 실제 망 필요)
#   python _tests/run.py -k mcal        이름에 mcal 이 들어간 구역만 (quick/all 과 같이 써도 된다)
#   옵션: -j N 갈래 수(기본 6) · --since REF quick 비교 기준(기본 HEAD) · --files a,b quick 에 바뀐 파일 직접 · --live 캐시 없이 실제 사이트 · --list 고른 구역만 보기
# 끝에 늘 'SUMMARY n / m', FAIL 줄 전부, 걸린 시간을 찍는다. 각 pw_*.py 는 지금처럼 혼자 돌려도 된다.
import os, re, sys, json, time, socket, argparse, subprocess, threading, functools, tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

HERE = Path(__file__).resolve().parent          # otk-test/_tests
HUBROOT = HERE.parent                           # otk-test
WORKSPACE = HUBROOT.parent                      # 로컬 서버가 여는 폴더 (D:\workspace)
# 결과는 모두 저장소 밖: %TEMP%\mudi-tests\<실행시각>\ (구역별 스크린샷·다운로드·로그·results.json), _netcache\, _timings.json
TMP = Path(os.environ.get('OTK_TEST_TMP') or Path(tempfile.gettempdir()) / 'mudi-tests')
KEEP_DAYS = 7   # 이보다 오래된 실행 폴더는 run.py 가 시작할 때 지운다

# ── 검사 파일 ── 이름: (파일, 구역으로 나뉘나, 묶음)   묶음 all = all·quick 대상, release = release 에서만(느리거나 서버를 따로 띄움)
FILES = {
    'features': ('pw_features.py', True, 'all'),
    'review':   ('pw_review1204.py', True, 'all'),
    'full':     ('pw_full.py', False, 'all'),
    'backup':   ('pw_backup.py', False, 'all'),
    'import':   ('pw_import.py', False, 'all'),
    'lint':     ('lint.py', False, 'all'),
    'offline':  ('pw_offline.py', False, 'all'),       # 12/5 갈래로 돌려도 안정(10초 안쪽)이라 all 에
    'origin':   ('pw_origin.py', False, 'all'),        # run.py 가 127.0.0.2:8766 서버도 띄운다
    'upgrade':  ('pw_upgrade.py', False, 'release'),   # 옛 허브를 복사해 따로 띄우고 실제 망이 필요 — release 에서만
}

# ── 어느 구역이 어느 허브 파일을 쓰나 (quick 이 고르는 표) ──────────────────────────────
# 구역 이름 → hub/ 파일 이름(.js 빼고, 띄어 쓰기). 구역을 새로 만들면 여기 한 줄 넣는다.
# 처음 값은 구역 코드가 직접 부르는 함수로 뽑았다(12/5). 화면을 거쳐 간접으로 쓰는 파일은 빠져 있을 수 있다 —
# quick 은 빠른 확인용, 내보내기 전엔 all.
MAP = {
    'features:basic':         'calendar catalog custom day notes prefs restore-stats search settings tabs',
    'features:extra':         'calendar catalog custom day extra import notes prefs restore-stats search settings tabs',
    'features:review1129':    'calendar catalog custom day extra search tabs',
    'features:records1129':   'calendar catalog custom day extra import notes restore-stats tabs',
    'features:daysheet1129':  'calendar custom day prefs search tabs',
    'features:dsrecv1129':    'calendar day tabs',
    'features:form1129':      'calendar catalog custom extra import search tabs',
    'features:mcal1129':      'calendar catalog custom search tabs',
    'features:xpcal1212':     'extra search tabs',
    'features:xpcast1231':    'extra search tabs',
    'features:mcal1130':      'catalog custom search tabs',
    'features:mcalDedup1130': 'calendar catalog custom search tabs',
    'features:mcalShade1130': 'calendar catalog custom search tabs',
    'features:sheetrec1130':  'calendar catalog extra search tabs',
    'features:mcalB2D1_1130': 'calendar catalog custom search tabs',
    'features:mcalSwipe1130': 'catalog search tabs',
    'features:mcalE1_1130':   'calendar catalog custom search tabs',
    'features:mcalC_1201':    'calendar catalog search tabs',
    'features:mcalBars_1201': 'catalog search tabs',
    'features:mcalMine_1201': 'calendar catalog custom search tabs',
    'features:evSess1207':    'search',
    'features:whatsnew1207':  'apps prefs settings init restore-stats',
    'review:bugs':            'catalog custom search tabs',
    'review:records':         'calendar catalog extra search settings tabs restore-stats',
    'review:weekstart':       'calendar prefs search',
    'review:monthedge':       'calendar catalog search tabs',
    'review:tabfold':         'catalog prefs search tabs',
    'review:actorworks':      'catalog search settings tabs',
    'review:showdiff':        'catalog prefs settings',
    'review:fixes':           'calendar catalog custom day extra prefs restore-stats search settings tabs',
    'review:day1204':         'calendar catalog custom day extra import search tabs',
    'review:fix1205':         'calendar catalog day prefs search tabs',
    'review:fix1205b':        'calendar catalog custom day extra import restore-stats search tabs',
    'review:cform1205':       'calendar catalog custom day prefs restore-stats search settings tabs',
    'review:evsplit1205':     'search',
    'review:fix1205d':        'calendar catalog custom day extra notes prefs search tabs',
    'review:fix1206':         'apps calendar catalog custom day extra import notes restore-stats search settings tabs',
    'review:fix1206b':        'apps calendar extra prefs search tabs',
    'review:fix1206c':        'apps app-form calendar catalog custom day extra notes prefs restore-stats search settings tabs init',
    'review:fix1206d':        'apps calendar catalog custom day extra notes search',
    'review:fix1206e':        'apps calendar catalog custom day extra notes search',
    'full':                   'app-form calendar catalog custom day extra notes prefs restore-stats search settings tabs',
    'backup':                 'notes restore-stats settings',
    'import':                 'catalog custom extra import notes prefs settings',
    'offline':                'sw',
    'origin':                 '',
    'upgrade':                'sw',
}
CORE = {'index.html', 'hub/apps.js', 'hub/init.js', 'hub/base.css'}   # 모든 화면이 처음에 쓰는 것 — 바뀌면 전부(all 묶음)
ALWAYS = ['full', 'lint']    # hub 쪽이 조금이라도 바뀌면 같이(기본 흐름 + 정적 검사)
CSS = {                      # CSS 는 그 화면 JS 를 쓰는 구역으로
    'hub/calendar.css': 'calendar',
    'hub/search.css':   'search',
    'hub/sheets.css':   'day extra custom notes settings app-form import',
}


# ── 고르기 ──
def all_units(include_release=False):
    units = []
    for key, (fn, split, group) in FILES.items():
        if group == 'release' and not include_release: continue
        if split:
            r = subprocess.run([sys.executable, '-W', 'ignore', str(HERE / fn), '--list'], capture_output=True, text=True, encoding='utf-8')
            units += [f'{key}:{s.strip()}' for s in r.stdout.splitlines() if s.strip()]
        else:
            units.append(key)
    return units


def changed_files(since):
    def git(*a):
        r = subprocess.run(['git', *a], cwd=HUBROOT, capture_output=True, text=True, encoding='utf-8')
        return [x.strip().replace('\\', '/') for x in r.stdout.splitlines() if x.strip()]
    return sorted(set(git('diff', '--name-only', since, '--', '.') + git('ls-files', '--others', '--exclude-standard', '--', '.')))


def quick_units(changed, units):
    """바뀐 파일 → 돌릴 구역. 이유도 같이 돌려준다."""
    pick, why = set(), []
    hubby = [f for f in changed if f.startswith('hub/') or f in ('index.html', 'sw.js')]
    if any(f in CORE for f in hubby):
        why.append('핵심 파일(' + ', '.join(f for f in hubby if f in CORE) + ') → 전부')
        return [u for u in units if FILES[u.split(':')[0]][2] == 'all'], why
    names = set()
    for f in hubby:
        if f == 'sw.js': names.add('sw')
        elif f.endswith('.js'): names.add(Path(f).stem)
        elif f in CSS: names.update(CSS[f].split())
    for u in units:
        if names & set(MAP.get(u, '').split()): pick.add(u)
    if hubby:
        pick.update(u for u in units if u in ALWAYS)
        why.append('허브 파일 ' + ', '.join(hubby) + ' → ' + ' '.join(sorted(names)))
    # 검사 파일만 바뀌면 그 파일 구역만. 공용 도구(pwkit.py·run.py)는 quick 에선 따로 안 돌리고 all 을 권한다
    for f in changed:
        if not f.startswith('_tests/'): continue
        name = Path(f).name
        if name in ('pwkit.py', 'run.py'):
            why.append(f'{name} 바뀜 → quick 에선 안 돌림, 내보내기 전 run.py all 로 확인')
        for key, (fn, _, _) in FILES.items():
            if name == fn:
                pick.update(u for u in units if u.split(':')[0] == key); why.append(f'{name} → {key} 구역만')
    unmapped = [u for u in units if u not in MAP and u not in ('lint',)]
    if unmapped: why.append('표(MAP)에 없는 구역: ' + ', '.join(unmapped))
    return [u for u in units if u in pick], why


# ── 서버 ── (pwkit 의 여러 갈래 서버)
def port_free(host, port):
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex((host, port)) != 0


def serve(host, port):
    sys.path.insert(0, str(HERE))
    import pwkit
    return pwkit.serve(host, port, str(WORKSPACE))


# ── 돌리기 ──
def clean_old(days=KEEP_DAYS):
    """7일 지난 실행 폴더 지우기 — _ 로 시작하는 것(캐시·시간 기록)은 둔다."""
    import shutil
    if not TMP.is_dir(): return 0
    cut, n = time.time() - days * 86400, 0
    for d in TMP.iterdir():
        if d.is_dir() and not d.name.startswith('_') and d.stat().st_mtime < cut:
            shutil.rmtree(d, ignore_errors=True); n += 1
    return n


def run_unit(u, env, logdir):
    key, _, sec = u.partition(':')
    fn = FILES[key][0]
    out = logdir / u.replace(':', '_')
    out.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, '-W', 'ignore', str(HERE / fn)]
    if key != 'lint' and key not in ('offline', 'origin', 'upgrade'): cmd.append(str(out))
    if sec: cmd += ['--only', sec]
    t0 = time.time()
    try:
        r = subprocess.run(cmd, cwd=HUBROOT, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=900)
        text, code = r.stdout + r.stderr, r.returncode
    except subprocess.TimeoutExpired as ex:
        text, code = (ex.stdout or '') if isinstance(ex.stdout, str) else '', 'timeout'
    dt = time.time() - t0
    (logdir / (u.replace(':', '_') + '.log')).write_text(text, encoding='utf-8')
    lines = [l for l in text.splitlines() if l.startswith('PASS ') or l.startswith('FAIL ')]
    m = re.findall(r'^SUMMARY (\d+) / (\d+)', text, re.M)
    if not m or (code not in (0, 1)):
        tail = ' | '.join(l for l in text.strip().splitlines()[-3:])[:300]
        lines.append(f'FAIL [{u}] 끝까지 못 돎 (exit {code}): {tail}')
    return u, lines, dt


def main():
    ap = argparse.ArgumentParser(description='mu:di 허브 검사 — quick / all / release, -k 낱말')
    ap.add_argument('mode', nargs='?', default=None, choices=['quick', 'all', 'release'])
    ap.add_argument('-k', dest='word', help='이름에 이 낱말이 들어간 구역만')
    ap.add_argument('-j', type=int, default=int(os.environ.get('OTK_JOBS', 6)), help='동시에 돌릴 갈래 수')
    ap.add_argument('--since', default='HEAD', help='quick: 이것과 비교(기본 HEAD = 아직 커밋 안 한 것)')
    ap.add_argument('--live', action='store_true', help='github 데이터를 캐시 없이 실제 사이트에서')
    ap.add_argument('--files', help='quick: git 대신 이 파일들이 바뀐 걸로 (쉼표, 예: hub/day.js,hub/sheets.css)')
    ap.add_argument('--list', action='store_true', help='돌릴 구역만 보여 주고 끝')
    a = ap.parse_args()
    mode = a.mode or ('all' if a.word else 'quick')
    t0 = time.time()

    units = all_units(include_release=(mode in ('release', 'quick') or bool(a.word)))
    if mode == 'quick':
        ch = [x.strip() for x in a.files.split(',') if x.strip()] if a.files else changed_files(a.since)
        units, why = quick_units(ch, units)
        print(f'quick — 바뀐 파일 {len(ch)}개 ' + ('(--files)' if a.files else f'(git diff {a.since} + 새 파일)'))
        for w in why: print('  ' + w)
    elif mode == 'all':
        units = [u for u in units if FILES[u.split(':')[0]][2] == 'all' or (a.word and a.word.lower() in u.lower())]
    if a.word:
        units = [u for u in units if a.word.lower() in u.lower()]
    print(f'{mode}{" -k " + a.word if a.word else ""}: 구역 {len(units)}개, {a.j}갈래')
    if a.list or not units:
        for u in units: print('  ' + u)
        if not units: print('돌릴 구역 없음\nSUMMARY 0 / 0')
        return

    # 서버 — OTK_BASE 가 있으면 그것, 없으면 여러 갈래 서버를 직접 띄운다(8765 가 비면 8765, 아니면 빈 포트)
    base = os.environ.get('OTK_BASE')
    servers = []
    if not base:
        port = 8765 if port_free('127.0.0.1', 8765) else 0
        srv = serve('127.0.0.1', port); servers.append(srv)
        base = f'http://127.0.0.1:{srv.server_address[1]}/otk-test/'
    if 'origin' in units and port_free('127.0.0.2', 8766):
        try: servers.append(serve('127.0.0.2', 8766))
        except OSError as ex: print('127.0.0.2:8766 서버를 못 띄움:', ex)
    print('서버', base)
    if not a.live:   # 하루 지난 github 캐시는 여기서 한 번에 새로 받는다
        sys.path.insert(0, str(HERE)); os.environ['OTK_RUN_T0'] = str(t0)
        import pwkit
        got, bad = pwkit.warm()
        if got or bad: print(f'github 캐시 새로 받음 {got}개' + (f' · 못 받음 {bad}개(옛 것 그대로)' if bad else ''))

    n_old = clean_old()
    if n_old: print(f'{KEEP_DAYS}일 지난 실행 폴더 {n_old}개 지움')
    logdir = TMP / time.strftime('%Y%m%d_%H%M%S')
    logdir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, OTK_BASE=base, UPG_DIR=str(logdir / 'upgrade_tmp'), OTK_TEST_TMP=str(TMP), OTK_RUN_T0=str(t0), PYTHONIOENCODING='utf-8', PYTHONUNBUFFERED='1')
    if a.live: env['OTK_LIVE'] = '1'

    # 오래 걸리던 것부터(지난번 시간) — 갈래가 고르게 끝나게
    tfile = TMP / '_timings.json'
    try: last = json.loads(tfile.read_text(encoding='utf-8'))
    except Exception: last = {}
    order = sorted(units, key=lambda u: -last.get(u, 60))
    results = {}
    done = 0
    lock = threading.Lock()
    def job(u):
        nonlocal done
        r = run_unit(u, env, logdir)
        with lock:
            done += 1; results[u] = r
            p = sum(1 for l in r[1] if l.startswith('PASS ')); n = len(r[1])
            print(f'[{done:2d}/{len(units)}] {"ok  " if p == n else "FAIL"} {u:28s} {p:3d}/{n:<3d} {r[2]:6.1f}s', flush=True)
    # release 묶음(pw_upgrade)은 다른 갈래가 다 끝난 뒤 혼자 — 실제 github 에서 작품 50여 개를 받는데,
    # 크롬 여섯이 같이 돌면 늦어져 '앞으로 4 회차 있는 정보만 작품 없음'으로 멈췄다(12/5)
    solo = [u for u in order if FILES[u.split(':')[0]][2] == 'release']
    with ThreadPoolExecutor(max_workers=max(1, a.j)) as ex:
        list(ex.map(job, [u for u in order if u not in solo]))
    for u in solo: job(u)
    for s in servers: s.shutdown()

    last.update({u: round(results[u][2], 1) for u in results})
    try: TMP.mkdir(parents=True, exist_ok=True); tfile.write_text(json.dumps(last, indent=1, ensure_ascii=False), encoding='utf-8')
    except Exception: pass
    # 결과 모음(검사 이름 비교용) — 구역 순서대로
    allines = [(u, l) for u in units for l in results[u][1]]
    (logdir / 'results.json').write_text(json.dumps([[u, l] for u, l in allines], ensure_ascii=False, indent=0), encoding='utf-8')
    fails = [(u, l) for u, l in allines if l.startswith('FAIL ')]
    npass = sum(1 for _, l in allines if l.startswith('PASS '))
    el = time.time() - t0
    print()
    if fails:
        print(f'FAIL {len(fails)}개:')
        for u, l in fails: print(f'  [{u}] {l}')
    print(f'\nSUMMARY {npass} / {len(allines)}')
    print(f'걸린 시간 {el:.0f}s ({el / 60:.1f}분)')
    print(f'결과 폴더: {logdir}')
    sys.exit(0 if not fails else 1)


if __name__ == '__main__':
    main()
