# 허브 코드(index.html 이 <script src> 로 부르는 hub/*.js)를 deno lint 로 정적 검사한다. 줄 번호는 각 파일 그대로.
# 덤으로 sw.js 가 index.html 이 부르는 hub/ 파일을 모두 미리 받아 두는지 확인한다(빠지면 오프라인이 깨진다).
# 실행: python _tests/lint.py   (deno 필요)
import re, subprocess, sys
from pathlib import Path

root = Path(__file__).parent.parent
html = (root / 'index.html').read_text(encoding='utf-8-sig')
js = re.findall(r'<script src="(hub/[^"]+\.js)"></script>', html)
css = re.findall(r'<link rel="stylesheet" href="(hub/[^"]+\.css)">', html)

sw = (root / 'sw.js').read_text(encoding='utf-8-sig')
missing = [f for f in js + css if f"BASE + '/{f}'" not in sw]
if missing:
    print('sw.js PRECACHE_URLS 에 없는 파일:', ', '.join(missing))

# 허브는 함수 선언을 전역에 두고 onclick 에서 부른다 — 쓰지 않는 변수·빈 catch 같은 건 일부러 끈다
r = subprocess.run(['deno', 'lint', '--rules-exclude=no-unused-vars,no-inner-declarations,no-empty,prefer-const,no-window,no-window-prefix',
                    *[str(root / f) for f in js]],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
out = re.sub(r'\x1b\[[0-9;]*m', '', r.stdout + r.stderr)
out = re.sub(r'(?:file:///)?' + re.escape(str(root)).replace('\\\\', r'[\\/]') + r'[\\/]hub[\\/]', 'hub/', out, flags=re.I)
print(out)
# run.py 가 모아 볼 수 있게 PASS/FAIL 두 줄 — 끝내는 코드(exit)는 예전 그대로
KNOWN = ("'pickFilterActor'", "'ensureExtraApp'")   # 알고 있는 require-await 2건
errs = re.findall(r'error\[([\w-]+)\]: (.*)', out)
new = [f'{k}: {m}' for k, m in errs if not (k == 'require-await' and any(n in m for n in KNOWN))]
ok_run = r.returncode == 0 or bool(errs)   # deno 가 아예 안 돈 경우(없음 등)는 FAIL
print(('PASS ' if not missing else 'FAIL ') + 'lint: sw.js 가 index.html 의 hub 파일을 모두 미리 받음' + (f'  [{", ".join(missing)}]' if missing else ''))
print(('PASS ' if ok_run and not new else 'FAIL ') + 'lint: deno lint 새 지적 없음(알고 있는 require-await 2건 빼고)' + (f'  [{"; ".join(new)[:300]}]' if new else '' if ok_run else f'  [deno 실행 실패 {r.returncode}]'))
print(f'SUMMARY {int(not missing) + int(ok_run and not new)} / 2')
sys.exit(r.returncode or (1 if missing else 0))
