#!/usr/bin/env python3
"""로컬에서 사이트를 띄워 모바일/데스크톱 화면을 캡처하고 레이아웃을 점검합니다.
사용: python3 tools/screenshot.py [--port 8765]
"""

import argparse
import functools
import http.server
import os
import socketserver
import threading
from pathlib import Path

# 이 작업 환경에는 크로미엄이 쓰는 시스템 라이브러리가 없어, 미리 받아둔 .so 경로를 붙입니다.
LIB_DIRS = [
    "/workspace/.tooling/tmp/cdeps/libs/usr/lib/x86_64-linux-gnu",
    "/workspace/.tooling/root/usr/lib/x86_64-linux-gnu",
    "/workspace/.local/chromedeps/usr/lib/x86_64-linux-gnu",
]
os.environ["LD_LIBRARY_PATH"] = ":".join(LIB_DIRS + [os.environ.get("LD_LIBRARY_PATH", "")])
CHROME = "/workspace/.cache/ms-playwright/chromium-1259/chrome-linux64/chrome"

from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "shots"


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):  # noqa: D401
        pass


def serve(port: int):
    handler = functools.partial(Quiet, directory=str(ROOT))
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", port), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def check(page, label):
    overflow = page.evaluate(
        "() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})"
    )
    images = page.evaluate(
        "() => [...document.images].map(i => ({src: i.currentSrc || i.src, w: i.naturalWidth, h: i.naturalHeight, complete: i.complete}))"
    )
    broken = [i for i in images if i["complete"] and (i["w"] == 0 or i["h"] == 0)]
    small = [i for i in images if 0 < i["w"] < 200]
    print(f"[{label}] 가로 넘침: {overflow['sw']}px / 뷰포트 {overflow['iw']}px")
    print(f"[{label}] 이미지 {len(images)}장, 깨짐 {len(broken)}장, 작음 {len(small)}장")
    for i in broken:
        print("   깨진 이미지:", i["src"])
    return overflow, broken


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()

    SHOTS.mkdir(exist_ok=True)
    httpd = serve(args.port)
    url = f"http://127.0.0.1:{args.port}/"

    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME if Path(CHROME).exists() else None,
            args=["--no-sandbox", "--font-render-hinting=none"],
        )

        # ── 모바일 (아이폰 세로) ──
        ctx = browser.new_context(
            viewport={"width": 390, "height": 844},
            device_scale_factor=2,
            is_mobile=True,
            has_touch=True,
            user_agent=(
                "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
                "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
            ),
        )
        page = ctx.new_page()
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url, wait_until="networkidle")
        page.wait_for_selector(".card", timeout=8000)
        page.wait_for_timeout(600)
        check(page, "모바일/뉴스")
        page.screenshot(path=str(SHOTS / "mobile-01-news-top.png"))
        page.screenshot(path=str(SHOTS / "mobile-02-news-full.png"), full_page=True)

        page.click("#tab-deals")
        page.wait_for_timeout(500)
        check(page, "모바일/할인")
        page.screenshot(path=str(SHOTS / "mobile-03-deals.png"), full_page=True)

        # 첫 할인 카드만 따로
        deal = page.query_selector("#deal-list .card")
        if deal:
            deal.screenshot(path=str(SHOTS / "mobile-04-deal-card.png"))

        # 첫 뉴스 카드만 따로
        page.click("#tab-news")
        page.wait_for_timeout(300)
        news = page.query_selector("#news-list .card")
        if news:
            news.screenshot(path=str(SHOTS / "mobile-05-news-card.png"))

        # 아주 좁은 화면(360)에서도 확인
        page.set_viewport_size({"width": 360, "height": 780})
        page.wait_for_timeout(300)
        check(page, "모바일/360")
        page.screenshot(path=str(SHOTS / "mobile-06-360.png"))

        ctx.close()

        # ── 데스크톱 ──
        ctx2 = browser.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=1)
        page2 = ctx2.new_page()
        page2.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page2.on("pageerror", lambda e: errors.append(str(e)))
        page2.goto(url, wait_until="networkidle")
        page2.wait_for_selector(".card", timeout=8000)
        page2.wait_for_timeout(500)
        check(page2, "데스크톱/뉴스")
        page2.screenshot(path=str(SHOTS / "desktop-01-news.png"))
        page2.screenshot(path=str(SHOTS / "desktop-02-news-full.png"), full_page=True)
        page2.click("#tab-deals")
        page2.wait_for_timeout(400)
        page2.screenshot(path=str(SHOTS / "desktop-03-deals.png"), full_page=True)
        ctx2.close()
        browser.close()

    httpd.shutdown()
    print("콘솔 오류:", errors if errors else "없음")
    print("캡처:", SHOTS)


if __name__ == "__main__":
    main()
