#!/usr/bin/env python3
"""라이브 '검증 할인 한눈에 보기'를 모바일 390px에서 펼쳐 토스 4건 '선착순 특가' 표기를 확인·캡처합니다.

사용: python3 tools/verify_live_toss_glance.py --out shots/live-2026-12-20-toss-glance-badge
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
    ap.add_argument("--out", default="shots/live-2026-12-20-toss-glance-badge")
    ap.add_argument("--url", default=LIVE)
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
        page.goto(args.url, wait_until="networkidle")
        page.wait_for_selector("#deal-list .card", timeout=15000)
        page.wait_for_timeout(700)
        page.click("#tab-deals")
        page.wait_for_timeout(500)

        # 접힌 상태(상위 6건) 먼저 캡처
        gl = page.query_selector("#deal-glance")
        gl.screenshot(path=str(out / "live-m390-00-glance-collapsed.png"))

        # '전체 보기' 펼치기
        toggle = page.query_selector("#deal-glance .glance-toggle")
        if toggle:
            toggle.click()
            page.wait_for_timeout(500)

        info = page.evaluate(
            """() => {
              const nav = document.getElementById('deal-glance');
              const items = [...nav.querySelectorAll('li')].map((li) => {
                const b = li.querySelector('.g-deal-benefit');
                const s = li.querySelector('.g-deal-line strong');
                return {
                  brand: s ? s.innerText.trim() : '',
                  benefit: b ? b.innerText.replace(/\\s+/g, ' ').trim() : '',
                  lines: b ? b.querySelectorAll('br').length + 1 : 0,
                  visible: !!(li.offsetWidth || li.offsetHeight),
                };
              });
              const last = items[items.length - 1];
              const lines = [...nav.querySelectorAll('li')].map(li => {
                const r = li.getBoundingClientRect();
                return Math.round(r.width);
              });
              return {
                items,
                count: items.length,
                overflow: { sw: document.documentElement.scrollWidth, iw: window.innerWidth },
                toggle: (document.querySelector('#deal-glance .glance-toggle') || {}).innerText || '',
                liWidths: lines,
              };
            }"""
        )
        print(f"한눈에 보기 항목 {info['count']}건 · 토글 {info['toggle']!r}")
        for i, it in enumerate(info["items"], 1):
            mark = "  ← 선착순 특가" if "선착순 특가" in it["benefit"] else ""
            print(f"  {i:2d}. {it['brand']} | {it['benefit']} (줄 {it['lines']}){mark}")
        print(f"가로 넘침: {info['overflow']['sw']}px / 뷰포트 {info['overflow']['iw']}px")
        print(f"li 폭: {info['liWidths']}")

        # 펼친 목록 전체와 화면 캡처
        gl.screenshot(path=str(out / "live-m390-01-glance-expanded.png"))
        page.evaluate("() => document.getElementById('deal-glance').scrollIntoView({block: 'start'})")
        page.wait_for_timeout(300)
        page.screenshot(path=str(out / "live-m390-02-glance-expanded-viewport.png"))
        page.screenshot(path=str(out / "live-m390-03-deals-full.png"), full_page=True)
        ctx.close()
        browser.close()
    print("콘솔 오류:", errors if errors else "없음")
    print("저장:", out)


if __name__ == "__main__":
    main()
