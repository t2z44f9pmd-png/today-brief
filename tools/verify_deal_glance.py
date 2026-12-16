#!/usr/bin/env python3
"""검증 할인 한눈에 보기 점검 — 로컬 서버를 띄워 DOM(href/target/rel)·콘솔 오류·캡처를 확인합니다.

사용: python3 tools/verify_deal_glance.py [--url http://127.0.0.1:8765/] [--out shots/deal-glance]
--url 을 주면 라이브 주소(https://t2z44f9pmd-png.github.io/today-brief/)를 그대로 점검합니다.
"""

import argparse
import functools
import http.server
import json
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


def read_glance(page):
    return page.evaluate(
        """() => {
          const nav = document.getElementById('deal-glance');
          if (!nav) return {missing: true};
          const links = [...nav.querySelectorAll('a')].map(a => ({
            href: a.getAttribute('href'),
            target: a.getAttribute('target'),
            rel: a.getAttribute('rel'),
            text: a.innerText.replace(/\\s+/g, ' ').trim(),
            aria: a.getAttribute('aria-label'),
          }));
          return {
            hidden: nav.hidden,
            title: (nav.querySelector('h2') || {}).textContent || '',
            count: links.length,
            links,
            card3: document.querySelectorAll('#deal-list .card').length,
            visible: !!(nav.offsetWidth || nav.offsetHeight),
          };
        }"""
    )


def run(page, label, out_dir, errors):
    page.wait_for_selector("#deal-list .card", timeout=15000)
    page.wait_for_timeout(600)
    page.click("#tab-deals")
    page.wait_for_timeout(400)
    info = read_glance(page)
    print(f"[{label}] 한눈에 보기: hidden={info.get('hidden')} visible={info.get('visible')} 제목={info.get('title')!r} 항목={info.get('count')}건 · 상세 카드={info.get('card3')}장")
    for i, l in enumerate(info.get("links", []), 1):
        print(f"  {i}. {l['text']}")
        print(f"     href={l['href']} target={l['target']} rel={l['rel']}")
        print(f"     aria={l['aria']}")
    overflow = page.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
    print(f"[{label}] 가로 넘침: {overflow['sw']}px / 뷰포트 {overflow['iw']}px")
    imgs = page.evaluate(
        "() => [...document.images].map(i => ({src: i.currentSrc || i.src, w: i.naturalWidth, h: i.naturalHeight, complete: i.complete}))"
    )
    broken = [i for i in imgs if i["complete"] and (i["w"] == 0 or i["h"] == 0)]
    print(f"[{label}] 이미지 {len(imgs)}장 · 깨짐 {len(broken)}장")
    for b in broken:
        print("   깨진 이미지:", b["src"])

    out_dir.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(out_dir / f"{label}-deals-full.png"), full_page=True)
    page.screenshot(path=str(out_dir / f"{label}-deals-top.png"))
    page.locator("#deal-glance").screenshot(path=str(out_dir / f"{label}-deal-glance.png"))
    return info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--url", default="")
    ap.add_argument("--out", default="shots/deal-glance")
    args = ap.parse_args()

    httpd = None
    if args.url:
        url = args.url
    else:
        httpd = serve(args.port)
        url = f"http://127.0.0.1:{args.port}/"
    out_dir = ROOT / args.out
    errors = []
    result = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME if Path(CHROME).exists() else None,
            args=["--no-sandbox", "--font-render-hinting=none"],
        )
        # 모바일 390x844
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
        page.on("console", lambda m: errors.append(f"console:{m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(f"pageerror:{e}"))
        page.goto(url + "#deals", wait_until="networkidle")
        result["mobile"] = run(page, "mobile-390", out_dir, errors)
        ctx.close()

        ctx2 = browser.new_context(viewport={"width": 1280, "height": 1000}, device_scale_factor=1)
        page2 = ctx2.new_page()
        page2.on("console", lambda m: errors.append(f"console:{m.text}") if m.type == "error" else None)
        page2.on("pageerror", lambda e: errors.append(f"pageerror:{e}"))
        page2.goto(url + "#deals", wait_until="networkidle")
        result["desktop"] = run(page2, "desktop-1280", out_dir, errors)
        ctx2.close()
        browser.close()

    if httpd:
        httpd.shutdown()

    print("\n콘솔 오류:", errors if errors else "없음")
    (out_dir / "verification.json").write_text(
        json.dumps({"url": url, "errors": errors, **result}, ensure_ascii=False, indent=2)
    )
    print("결과:", out_dir / "verification.json")
    print("캡처:", out_dir)


if __name__ == "__main__":
    main()
