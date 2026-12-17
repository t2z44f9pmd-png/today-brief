#!/usr/bin/env python3
"""검증페이지 '검증 할인' 기본 탭 전환 점검.

- 해시 없이 들어오면 '검증 할인' 탭이 왼쪽·활성, 할인 화면이 먼저 보이는지
- '오늘의 뉴스' 탭을 누르면 뉴스로 정상 전환되는지
- #news / #deals 해시 직접 접속이 그대로 동작하는지
- 이미지 깨짐·가로 넘침·콘솔 오류가 없는지

사용:
    python3 tools/verify_deals_first.py --serve                        # 로컬 서버로 점검
    python3 tools/verify_deals_first.py --base https://…/today-brief/  # 라이브 점검
    (옵션) --out shots/live-2026-12-17-deals-first
"""

import argparse
import functools
import http.server
import os
import socketserver
import sys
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


def serve(port: int):
    handler = functools.partial(Quiet, directory=str(ROOT))
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", port), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def snapshot(page):
    return page.evaluate(
        """() => {
          const vis = el => !!el && !el.hidden && el.offsetParent !== null;
          const tabs = [...document.querySelectorAll('.tab')].map(t => ({
            id: t.id, text: t.textContent.trim(),
            selected: t.getAttribute('aria-selected'),
            left: Math.round(t.getBoundingClientRect().left),
          }));
          const glance = document.getElementById('deal-glance');
          return {
            tabs,
            panelDeals: vis(document.getElementById('panel-deals')),
            panelNews: vis(document.getElementById('panel-news')),
            dealHeading: (document.querySelector('#panel-deals h1') || {}).textContent || '',
            dealGlanceHeading: vis(glance) ? (glance.querySelector('h2') || {}).textContent || '' : '',
            dealCards: document.querySelectorAll('#deal-list .card').length,
            newsCards: document.querySelectorAll('#news-list .card').length,
            firstDealTitle: (document.querySelector('#deal-list .card .deal-title') || {}).textContent || '',
            hash: location.hash,
          };
        }"""
    )


def layout(page):
    return page.evaluate(
        """() => ({
          sw: document.documentElement.scrollWidth,
          iw: window.innerWidth,
          broken: [...document.images].filter(i => i.complete && (i.naturalWidth === 0 || i.naturalHeight === 0)).map(i => i.currentSrc || i.src),
          images: document.images.length,
        })"""
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--serve", action="store_true")
    ap.add_argument("--base", default="")
    ap.add_argument("--port", type=int, default=8791)
    ap.add_argument("--out", default="shots/live-2026-12-17-deals-first")
    args = ap.parse_args()

    out = ROOT / args.out
    out.mkdir(parents=True, exist_ok=True)

    httpd = serve(args.port) if args.serve else None
    base = args.base or f"http://127.0.0.1:{args.port}/"
    if not base.endswith("/"):
        base += "/"

    problems = []
    console_errors = []

    def note(ok, label, detail=""):
        print(("  OK   " if ok else "  FAIL ") + label + (f" — {detail}" if detail else ""))
        if not ok:
            problems.append(label + (f" ({detail})" if detail else ""))

    def attach(page, tag):
        page.on("console", lambda m: console_errors.append(f"[{tag}] {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: console_errors.append(f"[{tag}] {e}"))

    def default_checks(page, tag, prefix, mobile):
        page.goto(base, wait_until="networkidle")
        page.wait_for_selector("#deal-list .card, #deal-list .empty", timeout=15000)
        page.wait_for_timeout(500)
        s = snapshot(page)
        print(f"[{tag}] 탭 순서: {[(t['text'], t['left'], t['selected']) for t in s['tabs']]}")
        note(s["tabs"] and s["tabs"][0]["id"] == "tab-deals", f"{tag} 첫 번째 탭이 '검증 할인'", str(s["tabs"][:1]))
        note(s["tabs"] and s["tabs"][0]["selected"] == "true", f"{tag} '검증 할인' 활성(aria-selected)")
        note(
            s["tabs"] and s["tabs"][0]["left"] < s["tabs"][1]["left"],
            f"{tag} '검증 할인'이 왼쪽에 표시",
            f"{s['tabs'][0]['left']} < {s['tabs'][1]['left']}",
        )
        note(s["panelDeals"] and not s["panelNews"], f"{tag} 첫 화면은 할인 패널")
        note(s["dealHeading"] == "오늘 검증한 할인", f"{tag} '오늘 검증한 할인' 제목", s["dealHeading"])
        note(s["dealGlanceHeading"] == "검증 할인 한눈에 보기", f"{tag} '검증 할인 한눈에 보기'", s["dealGlanceHeading"])
        note(s["dealCards"] > 0, f"{tag} 할인 카드 표시", f"{s['dealCards']}건 · {s['firstDealTitle']}")
        note(s["hash"] == "", f"{tag} 해시 없이 접속 시 주소 그대로", s["hash"] or "(없음)")
        page.screenshot(path=str(out / f"{prefix}-01-default-deals.png"))
        page.screenshot(path=str(out / f"{prefix}-02-default-deals-full.png"), full_page=True)

        # 뉴스 탭 전환
        page.click("#tab-news")
        page.wait_for_timeout(500)
        s2 = snapshot(page)
        note(s2["panelNews"] and not s2["panelDeals"], f"{tag} '오늘의 뉴스' 탭 클릭 → 뉴스 화면")
        note(s2["tabs"][0]["selected"] == "false" and s2["tabs"][1]["selected"] == "true", f"{tag} 뉴스 탭 활성 표시")
        note(s2["newsCards"] > 0, f"{tag} 뉴스 카드 표시", f"{s2['newsCards']}건")
        note(s2["hash"] == "#news", f"{tag} 뉴스 탭 주소 #news", s2["hash"])
        page.screenshot(path=str(out / f"{prefix}-03-news-tab.png"))
        page.screenshot(path=str(out / f"{prefix}-04-news-tab-full.png"), full_page=True)

        # 다시 할인으로
        page.click("#tab-deals")
        page.wait_for_timeout(300)
        s3 = snapshot(page)
        note(s3["panelDeals"] and s3["hash"] == "#deals", f"{tag} 할인 탭 되돌아오기", s3["hash"])

        lay = layout(page)
        note(lay["sw"] <= lay["iw"], f"{tag} 가로 넘침 없음", f"{lay['sw']}px / 뷰포트 {lay['iw']}px")
        note(not lay["broken"], f"{tag} 이미지 깨짐 없음", f"{lay['images']}장")

    def hash_checks(ctx, tag):
        page = ctx.new_page()
        attach(page, tag + " 해시")
        page.goto(base + "#news", wait_until="networkidle")
        page.wait_for_selector("#news-list .card", state="visible", timeout=15000)
        page.wait_for_timeout(400)
        s = snapshot(page)
        note(s["panelNews"] and s["tabs"][1]["selected"] == "true", f"{tag} #news 해시로 들어오면 뉴스 탭", s["hash"])
        page.goto(base + "#deals", wait_until="networkidle")
        page.wait_for_selector("#deal-list .card, #deal-list .empty", state="visible", timeout=15000)
        page.wait_for_timeout(400)
        s = snapshot(page)
        note(s["panelDeals"] and s["tabs"][0]["selected"] == "true", f"{tag} #deals 해시로 들어오면 할인 탭", s["hash"])
        page.close()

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
            user_agent=(
                "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
                "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
            ),
        )
        page = ctx.new_page()
        attach(page, "모바일")
        default_checks(page, "모바일 390", "mobile", True)
        hash_checks(ctx, "모바일 390")
        ctx.close()

        ctx2 = browser.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=1)
        page2 = ctx2.new_page()
        attach(page2, "데스크톱")
        default_checks(page2, "데스크톱 1280", "desktop", False)
        hash_checks(ctx2, "데스크톱 1280")
        ctx2.close()
        browser.close()

    if httpd:
        httpd.shutdown()

    print("콘솔 오류:", console_errors if console_errors else "없음")
    if console_errors:
        problems.append(f"콘솔 오류 {len(console_errors)}건")
    print("캡처 폴더:", out)
    print("결과:", "통과" if not problems else "문제 " + str(len(problems)))
    for x in problems:
        print("  -", x)
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
