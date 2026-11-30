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
sys.exit(r.returncode or (1 if missing else 0))
