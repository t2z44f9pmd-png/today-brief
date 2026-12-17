#!/usr/bin/env python3
"""라이브 사이트를 모바일(390·360)과 데스크톱(1280)으로 캡처·검증합니다.

사용: python3 tools/live_check.py --out shots/live-2026-12-18-mobile-fix
"""

import argparse
import os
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="shots/live-check")
    args = ap.parse_args()
    out = ROOT / args.out
    out.mkdir(parents=True, exist_ok=True)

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
            user_agent=(
                "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
                "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
            ),
        )
        page = ctx.new_page()
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(LIVE, wait_until="networkidle")
        page.wait_for_selector(".card", timeout=15000)
        page.wait_for_timeout(800)

        def report(label):
            o = page.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
            chip = page.evaluate(
                "() => { const n = document.getElementById('visit-count');"
                " return n ? {text: n.innerText, hidden: n.hidden, w: Math.round(n.getBoundingClientRect().width)} : null; }"
            )
            heights = page.evaluate(
                "() => [...document.querySelectorAll('#deal-list .card')].map(c => Math.round(c.getBoundingClientRect().height))"
            )
            print(f"[{label}] 가로 {o['sw']}/{o['iw']} · 방문자칩 {chip} · 할인카드 높이 {heights}")

        report("모바일390")
        page.screenshot(path=str(out / "live-m390-00-top.png"))
        page.screenshot(path=str(out / "live-m390-03-deals-full.png"), full_page=True)
        head = page.query_selector("#panel-deals .day-head")
        head.screenshot(path=str(out / "live-m390-01-head.png"))
        for i, c in enumerate(page.query_selector_all("#deal-list .card")):
            c.screenshot(path=str(out / f"live-m390-deal{i+1}.png"))
        page.click("#tab-news")
        page.wait_for_timeout(500)
        for i, c in enumerate(page.query_selector_all("#news-list .card")):
            c.screenshot(path=str(out / f"live-m390-news{i+1}.png"))
        page.screenshot(path=str(out / "live-m390-05-news-full.png"), full_page=True)

        page.set_viewport_size({"width": 360, "height": 780})
        page.click("#tab-deals")
        page.wait_for_timeout(500)
        report("모바일360")
        page.screenshot(path=str(out / "live-m360-00-top.png"))
        page.screenshot(path=str(out / "live-m360-03-deals-full.png"), full_page=True)
        for i, c in enumerate(page.query_selector_all("#deal-list .card")):
            c.screenshot(path=str(out / f"live-m360-deal{i+1}.png"))
        ctx.close()

        ctx2 = browser.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=1)
        pg2 = ctx2.new_page()
        pg2.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg2.on("pageerror", lambda e: errors.append(str(e)))
        pg2.goto(LIVE, wait_until="networkidle")
        pg2.wait_for_selector(".card", timeout=15000)
        pg2.wait_for_timeout(800)
        o = pg2.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
        print(f"[데스크톱1280] 가로 {o['sw']}/{o['iw']}")
        pg2.screenshot(path=str(out / "live-d1280-00-top.png"))
        pg2.screenshot(path=str(out / "live-d1280-03-deals-full.png"), full_page=True)
        ctx2.close()
        browser.close()

    print("콘솔 오류:", errors if errors else "없음")
    print("저장:", out)


if __name__ == "__main__":
    main()
