#!/usr/bin/env python3
"""검증 할인 카드의 마감 날짜 칩(사진 오른쪽 위 1시 방향)과 헤드라인 줄바꿈을 확인합니다.

사용:
    python3 tools/verify_period_badge.py --url http://127.0.0.1:8765/
    python3 tools/verify_period_badge.py --url https://t2z44f9pmd-png.github.io/today-brief/ \
        --out shots/live-2026-12-20-badge-top-right

확인하는 것:
- 마감 날짜 칩(.deal-period-badge)이 사진(.card-media) 안 오른쪽 위(기본 top 10 / right 10)에 있고
  본문 헤드라인 옆(.deal-head .period)에는 없는지
- 할인 헤드라인(.rate-num)이 괄호 안에서 끊기지 않고, 한 줄에 들어가는 길이는 한 줄인지
- 가로 넘침(scrollWidth)이 없는지
- 사진이 없는 카드 / 사진을 불러오지 못한 카드에서 날짜 칩이 헤드라인 옆으로 폴백되는지
"""
import argparse
import json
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
UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)

MEASURE_JS = """() => {
  const out = {sw: document.documentElement.scrollWidth, iw: window.innerWidth, cards: []};
  document.querySelectorAll('#deal-list .card').forEach((c, i) => {
    const rate = c.querySelector('.deal-rate');
    const num = c.querySelector('.rate-num');
    const media = c.querySelector('.card-media');
    const badge = c.querySelector('.deal-period-badge');
    const headPeriod = c.querySelector('.deal-head .period');
    const range = document.createRange();
    range.selectNodeContents(num);
    const rects = [...range.getClientRects()].map(r => Math.round(r.width));
    let b = null;
    if (badge && media) {
      const br = badge.getBoundingClientRect();
      const mr = media.getBoundingClientRect();
      b = {
        text: badge.textContent,
        top: Math.round(br.top - mr.top),
        right: Math.round(mr.right - br.right),
        w: Math.round(br.width),
        h: Math.round(br.height),
        inside: br.left >= mr.left && br.right <= mr.right && br.top >= mr.top && br.bottom <= mr.bottom,
      };
    }
    out.cards.push({
      i: i + 1,
      text: num.textContent,
      lines: rects.length,
      widths: rects,
      rateW: Math.round(rate.getBoundingClientRect().width),
      badge: b,
      headPeriod: headPeriod ? headPeriod.textContent : null,
      hasMedia: !!media,
    });
  });
  return out;
}"""


def check_fallback(browser, url):
    """사진이 없는 카드 / 사진 로딩 실패 카드에서 날짜 칩이 헤드라인 옆으로 폴백되는지."""
    results = {}

    # 1) 사진 필드가 없는 과거 데이터
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, user_agent=UA)

    def strip_image(route):
        resp = route.fetch()
        data = resp.json()
        for d in data["days"][0]["deals"]:
            if d.get("period_short"):
                d.pop("image", None)
                break
        route.fulfill(response=resp, body=json.dumps(data), headers={"content-type": "application/json"})

    ctx.route("**/data/posts.json*", strip_image)
    page = ctx.new_page()
    page.goto(url, wait_until="networkidle")
    page.wait_for_selector("#deal-list .card", timeout=15000)
    page.wait_for_timeout(400)
    info = page.evaluate(MEASURE_JS)
    results["no_image_field"] = [c for c in info["cards"] if c["headPeriod"]][:1]
    ctx.close()

    # 2) 사진 URL은 있지만 이미지 요청이 실패하는 경우
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, user_agent=UA)

    def block_image(route):
        route.abort()

    ctx.route("**/assets/images/library/*.jpg", block_image)
    page = ctx.new_page()
    page.goto(url, wait_until="domcontentloaded")
    page.wait_for_selector("#deal-list .card", timeout=15000)
    page.wait_for_timeout(1200)
    info = page.evaluate(MEASURE_JS)
    results["image_load_error"] = [c for c in info["cards"] if c["headPeriod"]][:2]
    ctx.close()
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8765/")
    ap.add_argument("--out", default="shots/local-2026-12-20-badge-top-right")
    ap.add_argument("--skip-fallback", action="store_true")
    args = ap.parse_args()
    out = ROOT / args.out
    out.mkdir(parents=True, exist_ok=True)

    errors = []
    report = {"url": args.url, "viewports": {}}
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME if Path(CHROME).exists() else None,
            args=["--no-sandbox", "--font-render-hinting=none"],
        )
        for w in (390, 360):
            ctx = browser.new_context(
                viewport={"width": w, "height": 844},
                device_scale_factor=2,
                is_mobile=True,
                has_touch=True,
                user_agent=UA,
            )
            page = ctx.new_page()
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(args.url, wait_until="networkidle")
            page.wait_for_selector("#deal-list .card", timeout=15000)
            page.wait_for_timeout(700)
            info = page.evaluate(MEASURE_JS)
            report["viewports"][f"m{w}"] = info
            print(f"=== 모바일 {w}px · scrollWidth {info['sw']}/{info['iw']}")
            for c in info["cards"]:
                print(
                    f"  #{c['i']:>2} lines={c['lines']} widths={c['widths']} rateW={c['rateW']} "
                    f"badge={c['badge']} headPeriod={c['headPeriod']} text={c['text']!r}"
                )
            pg_full = out / f"live-m{w}-deals-full.png"
            page.screenshot(path=str(pg_full), full_page=True)
            # 카드 캡처는 고정 헤더를 잠시 풀어(같은 자리) 사진 위 칩이 가려지지 않게 합니다.
            page.add_style_tag(content=".topbar{position:static !important;}")
            page.wait_for_timeout(200)
            cards = page.query_selector_all("#deal-list .card")
            for i, c in enumerate(cards):
                c.screenshot(path=str(out / f"live-m{w}-deal{i + 1}.png"))
            page.click("#tab-news")
            page.wait_for_timeout(500)
            page.screenshot(path=str(out / f"live-m{w}-news-full.png"), full_page=True)
            ctx.close()

        # 데스크톱 1280
        ctx = browser.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=1)
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(args.url, wait_until="networkidle")
        page.wait_for_selector("#deal-list .card", timeout=15000)
        page.wait_for_timeout(600)
        info = page.evaluate(MEASURE_JS)
        report["viewports"]["d1280"] = info
        print(f"=== 데스크톱 1280px · scrollWidth {info['sw']}/{info['iw']}")
        for c in info["cards"][:2]:
            print(f"  #{c['i']} lines={c['lines']} widths={c['widths']} badge={c['badge']}")
        page.screenshot(path=str(out / "live-d1280-deals-full.png"), full_page=True)
        page.add_style_tag(content=".topbar{position:static !important;}")
        page.wait_for_timeout(200)
        page.query_selector_all("#deal-list .card")[0].screenshot(path=str(out / "live-d1280-deal1.png"))
        ctx.close()

        if not args.skip_fallback:
            fb = check_fallback(browser, args.url)
            report["fallback"] = fb
            print("=== 폴백 확인")
            print("  사진 필드 없음:", fb["no_image_field"])
            print("  이미지 로드 실패:", fb["image_load_error"])
        browser.close()

    report["console_errors"] = errors
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("콘솔 오류:", errors if errors else "없음")
    print("저장:", out)


if __name__ == "__main__":
    main()
