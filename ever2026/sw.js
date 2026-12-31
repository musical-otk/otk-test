const CACHE_NAME = 'ever2026-v39';   // v39: 정산판 배우 사진 머리 크기·위치 맞춤 / v37: 12/29~1/3 LUCKY DRAW WEEK·12/29 스페셜 커튼콜 추가 /v36: 12/24~26 Merry Christmas 카드 증정 3회차 / v35: 12/22~27 띠부 스티커 증정·스페셜 커튼콜 9회차 / v34: 12/15~20 스페셜 커튼콜 9회차·더블 적립 WEEK / v32: 블랙마켓 멤버십카드 증정 9회차 / v31: 정산판 기간을 공연 기간으로 고정(그림에 굽기) / v30: 띠 끔(SHOW_RUN=false) / v29: 띠 눈금 → 점   // v28: 공연 기간 띠를 좌석도 아래로(카드 1200×900) / v27: 정산판 아래 공연 기간 띠(카드 1200×1020) / v26: 정산판 그림을 ?v=버전 으로 받음(옛 그림 캐시와 어긋남 방지) / v25: 정산판을 구운 그림 + canvas 로 (recap.html·recap/) — 처음 열 때 받아 캐시에 남는다 (아래 fetch)
const CACHE_PREFIX = 'ever2026-';   // 같은 origin 의 다른 앱 캐시는 건드리지 않는다
const NO_CACHE = /[?&]t=\d+/;   // 스케줄·이벤트 json 은 매번 새 주소라 캐시에 쌓지 않는다
// 폴더 배포라 주소가 /ever2026/ (실서비스) 또는 /otk-test/ever2026/ (테스트) — sw.js 위치에서 구한다
const BASE = self.location.pathname.replace(/\/sw\.js$/, '');

const PRECACHE_URLS = [
  BASE + '/',
  BASE + '/index.html',
  BASE + '/manifest.json',
  BASE + '/icon-192.png',
  BASE + '/apple-touch-icon.png',
  BASE + '/icon-512.png',
];

self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_NAME).then(cache => cache.addAll(PRECACHE_URLS))
  );
  self.skipWaiting();
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k.startsWith(CACHE_PREFIX) && k !== CACHE_NAME).map(k => caches.delete(k)))
    )
  );
  self.clients.claim();
});

// 모든 리소스 네트워크 우선 — 오프라인 시만 캐시 폴백
self.addEventListener('fetch', event => {
  event.respondWith(
    fetch(event.request)
      .then(response => {
        if (response && response.status === 200 && event.request.method === 'GET' && !NO_CACHE.test(event.request.url)) {
          const clone = response.clone();
          caches.open(CACHE_NAME).then(cache => cache.put(event.request, clone));
        }
        return response;
      })
      // 딥링크(?date=...)로 들어오면 주소가 달라 캐시에 없다.
      // 오프라인일 때 화면이 아예 안 뜨므로 화면 이동은 앱 첫 페이지로 되돌린다.
      .catch(() => caches.match(event.request).then(hit =>
        hit || (event.request.mode === 'navigate' ? caches.match(BASE + '/') : undefined)))
  );
});
