#!/usr/bin/env python3
"""모바일 390/360에서 화면·카드·목록을 캡처합니다(로컬).

사용: python3 tools/mobile_shots.py --out shots/local-mobile-YYYY-MM-DD --port 8772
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


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve(port):
    handler = functools.partial(Quiet, directory=str(ROOT))
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", port), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8772)
    ap.add_argument("--out", default="shots/local-mobile")
    ap.add_argument("--only", default="", help="390 또는 360 지정 시 그 폭만")
    args = ap.parse_args()

    out = ROOT / args.out
    out.mkdir(parents=True, exist_ok=True)
    httpd = serve(args.port)
    url = f"http://127.0.0.1:{args.port}/"
    errors = []

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME if Path(CHROME).exists() else None,
            args=["--no-sandbox", "--font-render-hinting=none"],
        )
        for width, height in [(390, 844), (360, 780)]:
            if args.only and str(width) != args.only:
                continue
            ctx = browser.new_context(
                viewport={"width": width, "height": height},
                device_scale_factor=2,
                is_mobile=True,
                has_touch=True,
            )
            page = ctx.new_page()
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(url, wait_until="networkidle")
            page.wait_for_selector(".card", timeout=8000)
            page.wait_for_timeout(500)

            o = page.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
            print(f"[{width}] 가로 넘침 {o}")

            page.screenshot(path=str(out / f"m{width}-00-top.png"))
            head = page.query_selector("#panel-deals .day-head")
            head.screenshot(path=str(out / f"m{width}-01-head.png"))
            gl = page.query_selector("#deal-glance")
            if gl and gl.is_visible():
                gl.screenshot(path=str(out / f"m{width}-02-glance.png"))
            cards = page.query_selector_all("#deal-list .card")
            print(f"[{width}] 할인 카드 {len(cards)}개")
            for i, c in enumerate(cards):
                c.screenshot(path=str(out / f"m{width}-deal{i+1}.png"))
                box = c.bounding_box()
                print(f"   deal{i+1} 높이 {round(box['height'])}px, 폭 {round(box['width'])}px")
            page.screenshot(path=str(out / f"m{width}-03-deals-full.png"), full_page=True)

            page.click("#tab-news")
            page.wait_for_timeout(400)
            page.screenshot(path=str(out / f"m{width}-04-news-top.png"))
            news = page.query_selector_all("#news-list .card")
            print(f"[{width}] 뉴스 카드 {len(news)}개")
            for i, c in enumerate(news):
                c.screenshot(path=str(out / f"m{width}-news{i+1}.png"))
            page.screenshot(path=str(out / f"m{width}-05-news-full.png"), full_page=True)
            ctx.close()
        browser.close()
    httpd.shutdown()
    print("콘솔 오류:", errors if errors else "없음")
    print("저장:", out)


if __name__ == "__main__":
    main()
