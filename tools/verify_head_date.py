#!/usr/bin/env python3
"""두 탭 상단 제목·날짜 줄 점검(2026-12-19 지시).

검증 할인: '오늘 검증한 할인' 아래 오늘 날짜·요일
오늘의 뉴스: '오늘 검증한 뉴스' 아래 같은 날짜·요일
 + 가로 넘침 0 · 콘솔 오류 0 · 탭 전환/한눈에 보기 이동/지난 브리핑 날짜 변경 확인

사용: python3 tools/verify_head_date.py [--url https://...] [--out shots/live-...]
      (--url 생략 시 로컬 저장소를 임시 서버로 띄워 확인)
"""

import argparse
import functools
import http.server
import os
import socketserver
import threading
from pathlib import Path

LIB_DIRS = [
    "/workspace/.tooling/tmp/cdeps/libs/usr/lib/x86_64-linux-gnu",
    "/workspace/.tooling/root/usr/lib/x86_64-linux-gnu",
    "/workspace/.local/chromedeps/usr/lib/x86_64-linux-gnu",
]
os.environ["LD_LIBRARY_PATH"] = ":".join(LIB_DIRS + [os.environ.get("LD_LIBRARY_PATH", "")])
CHROME = "/workspace/.cache/ms-playwright/chromium-1259/chrome-linux64/chrome"

from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LIVE = "https://t2z44f9pmd-png.github.io/today-brief/"

META = """() => {
  const t = id => { const n = document.getElementById(id); return n ? n.innerText.trim() : null; };
  const head = sel => { const n = document.querySelector(sel); return n ? n.innerText.replace(/\\n+/g, ' | ') : null; };
  return {
    dealsHead: head('#panel-deals .day-head'),
    newsHead: head('#panel-news .day-head'),
    dealDate: t('deal-date'),
    dayDate: t('day-date'),
    dayTitle: t('day-title'),
    dealDateH: Math.round(document.getElementById('deal-date').getBoundingClientRect().height),
    dayDateH: Math.round(document.getElementById('day-date').getBoundingClientRect().height),
    dealDateWeek: (document.querySelector('#deal-date .weekday') || {}).textContent || null,
    dayDateWeek: (document.querySelector('#day-date .weekday') || {}).textContent || null,
  };
}"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="")
    ap.add_argument("--out", default="shots/local-head-date")
    ap.add_argument("--port", type=int, default=8793)
    args = ap.parse_args()

    out = ROOT / args.out
    out.mkdir(parents=True, exist_ok=True)

    httpd = None
    url = args.url
    if not url:
        handler = functools.partial(Quiet, directory=str(ROOT))
        socketserver.TCPServer.allow_reuse_address = True
        httpd = socketserver.TCPServer(("127.0.0.1", args.port), handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{args.port}/"

    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME if Path(CHROME).exists() else None,
            args=["--no-sandbox", "--font-render-hinting=none"],
        )
        ctx = browser.new_context(
            viewport={"width": 390, "height": 844},
            device_scale_factor=2,
            is_mobile=True,
            has_touch=True,
        )
        page = ctx.new_page()
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url, wait_until="networkidle")
        page.wait_for_selector("#deal-list .card", timeout=15000)
        page.wait_for_timeout(700)

        def overflow(label):
            o = page.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
            print(f"[{label}] 가로 {o['sw']}/{o['iw']}")
            return o

        # 검증 할인 탭 (기본)
        page.evaluate("() => window.scrollTo(0, 0)")
        page.wait_for_timeout(300)
        page.screenshot(path=str(out / "mobile-390-deals-top.png"))
        page.query_selector("#panel-deals .day-head").screenshot(path=str(out / "mobile-390-deals-head.png"))
        m = page.evaluate(META)
        print("[검증 할인 상단]", m["dealsHead"])
        print("   날짜 줄:", repr(m["dealDate"]), "요일 span:", repr(m["dealDateWeek"]), "높이", m["dealDateH"])
        d1 = overflow("390 검증 할인")
        deals_cards = len(page.query_selector_all("#deal-list .card"))

        # 한눈에 보기 첫 항목 → 할인 카드 이동 (기존 기능)
        jumped = page.evaluate(
            """() => {
              const a = document.querySelector('#deal-glance ol a');
              if (!a) return null;
              a.click();
              const id = a.getAttribute('href').slice(1);
              const card = document.getElementById(id);
              return card ? Math.round(card.getBoundingClientRect().top) : 'no-card';
            }"""
        )
        page.wait_for_timeout(900)
        print("   한눈에 보기 첫 항목 클릭 후 대상 카드 top:", jumped)
        page.evaluate("() => window.scrollTo(0, 0)")

        # 오늘의 뉴스 탭
        page.click("#tab-news")
        page.wait_for_timeout(500)
        page.evaluate("() => window.scrollTo(0, 0)")
        page.wait_for_timeout(300)
        page.screenshot(path=str(out / "mobile-390-news-top.png"))
        page.query_selector("#panel-news .day-head").screenshot(path=str(out / "mobile-390-news-head.png"))
        m2 = page.evaluate(META)
        print("[오늘의 뉴스 상단]", m2["newsHead"])
        print("   제목:", repr(m2["dayTitle"]), "날짜 줄:", repr(m2["dayDate"]), "요일 span:", repr(m2["dayDateWeek"]), "높이", m2["dayDateH"])
        d2 = overflow("390 오늘의 뉴스")
        news_cards = len(page.query_selector_all("#news-list .card"))
        print("   카드 수 — 할인", deals_cards, "· 뉴스", news_cards)

        # 지난 브리핑 선택 → 두 탭 날짜 줄이 그 날짜로 바뀌는지(동적 렌더링)
        page.evaluate("() => window.scrollTo(0, 0)")
        page.click("#tab-deals")
        page.wait_for_timeout(300)
        arch = page.query_selector("#archive-list .archive-item")
        if arch:
            arch.click()
            page.wait_for_timeout(500)
            m3 = page.evaluate(META)
            print("   지난 브리핑 클릭 후 — 할인:", repr(m3["dealDate"]), "· 뉴스:", repr(m3["dayDate"]))
            page.reload(wait_until="networkidle")
            page.wait_for_selector("#deal-list .card", timeout=15000)

        # 360 좁은 화면
        page.set_viewport_size({"width": 360, "height": 780})
        page.wait_for_timeout(400)
        overflow("360 검증 할인")
        page.screenshot(path=str(out / "mobile-360-deals-top.png"))
        page.click("#tab-news")
        page.wait_for_timeout(400)
        page.evaluate("() => window.scrollTo(0, 0)")
        overflow("360 오늘의 뉴스")
        page.screenshot(path=str(out / "mobile-360-news-top.png"))
        ctx.close()

        # 데스크톱 1280
        ctx2 = browser.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=1)
        pg2 = ctx2.new_page()
        pg2.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg2.on("pageerror", lambda e: errors.append(str(e)))
        pg2.goto(url, wait_until="networkidle")
        pg2.wait_for_selector("#deal-list .card", timeout=15000)
        pg2.wait_for_timeout(600)
        o = pg2.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
        print(f"[데스크톱1280] 가로 {o['sw']}/{o['iw']}")
        pg2.screenshot(path=str(out / "desktop-1280-deals-top.png"))
        pg2.click("#tab-news")
        pg2.wait_for_timeout(400)
        pg2.evaluate("() => window.scrollTo(0, 0)")
        pg2.screenshot(path=str(out / "desktop-1280-news-top.png"))
        ctx2.close()
        browser.close()

    if httpd:
        httpd.shutdown()

    ok = (
        not errors
        and d1["sw"] <= d1["iw"]
        and d2["sw"] <= d2["iw"]
        and deals_cards > 0
        and news_cards > 0
    )
    print("콘솔 오류:", errors if errors else "없음")
    print("저장:", out)
    print("결과:", "OK" if ok else "확인 필요")


if __name__ == "__main__":
    main()
