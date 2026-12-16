#!/usr/bin/env python3
"""검증 할인 한눈에 보기 클릭 → 같은 페이지 할인 카드 이동 점검.

각 항목을 실제로 클릭해 ① 새 창/새 탭이 열리지 않는지 ② 해당 할인 카드로
스크롤·포커스가 이동하는지 ③ 카드의 '할인 혜택 바로가기'는 여전히 공식
URL을 새 창으로 여는지 ④ 콘솔 오류가 없는지 확인하고 캡처를 남깁니다.

사용: python3 tools/verify_deal_jump.py [--url http://127.0.0.1:8771/] [--out shots/deal-jump]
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


GLANCE_LINKS = """() => [...document.querySelectorAll('#deal-glance a')].map(a => ({
  href: a.getAttribute('href'),
  target: a.getAttribute('target'),
  rel: a.getAttribute('rel'),
  text: a.innerText.replace(/\\s+/g, ' ').trim(),
  aria: a.getAttribute('aria-label'),
}))"""

CARD_STATE = """(id) => {
  const el = document.getElementById(id);
  if (!el) return {missing: true};
  const r = el.getBoundingClientRect();
  const head = document.querySelector('.topbar');
  return {
    id: el.id,
    top: Math.round(r.top),
    headBottom: Math.round(head ? head.getBoundingClientRect().bottom : 0),
    inView: r.top < window.innerHeight && r.bottom > 0,
    scrollY: Math.round(window.scrollY),
    active: document.activeElement ? document.activeElement.id : '',
    hash: location.hash,
  };
}"""


def settle(page, timeout_ms=2500):
    """부드러운 스크롤이 멈출 때까지 기다립니다."""
    page.wait_for_timeout(150)
    last = None
    waited = 0
    while waited < timeout_ms:
        y = page.evaluate("() => Math.round(window.scrollY)")
        if y == last:
            return y
        last = y
        page.wait_for_timeout(150)
        waited += 150
    return last


def run(page, ctx, label, out_dir, errors):
    page.wait_for_selector("#deal-glance a", timeout=15000)
    page.wait_for_timeout(700)
    if page.evaluate("() => location.hash") != "#deals":
        page.click("#tab-deals")
        page.wait_for_timeout(300)

    links = page.evaluate(GLANCE_LINKS)
    print(f"[{label}] 항목 {len(links)}건")
    rows = []
    for i, l in enumerate(links, 1):
        print(f"  {i}. {l['text']} href={l['href']} target={l['target']} rel={l['rel']}")
        print(f"     aria={l['aria']}")

    popups = []
    ctx.on("page", lambda p: popups.append(p.url))

    for i in range(len(links)):
        link = page.locator("#deal-glance a").nth(i)
        target_id = (links[i]["href"] or "").lstrip("#")
        before_pages = len(ctx.pages)
        before = page.evaluate(CARD_STATE, target_id)
        page.evaluate("() => window.scrollTo(0, 0)")
        page.wait_for_timeout(250)
        link.click()
        page.wait_for_timeout(400)
        settle(page)
        page.wait_for_timeout(250)
        after = page.evaluate(CARD_STATE, target_id)
        cta = page.evaluate(
            """(id) => {const c = document.querySelector('#' + id + ' .cta');
              return c ? {href: c.getAttribute('href'), target: c.getAttribute('target'), rel: c.getAttribute('rel'), text: c.innerText.trim()} : null;}""",
            target_id,
        )
        jumped = (
            not after.get("missing")
            and after["inView"]
            and after["scrollY"] > before["scrollY"]
            and abs(after["top"] - after["headBottom"]) < 80
        )
        row = {
            "index": i + 1,
            "text": links[i]["text"],
            "target_id": target_id,
            "new_page_opened": len(ctx.pages) > before_pages,
            "popups": list(popups),
            "scroll_before": before["scrollY"],
            "scroll_after": after["scrollY"],
            "card_top": after.get("top"),
            "header_bottom": after.get("headBottom"),
            "card_in_view": after.get("inView"),
            "focused": after.get("active") == target_id,
            "hash_after": after.get("hash"),
            "jump_ok": jumped,
            "cta": cta,
        }
        rows.append(row)
        print(
            f"     → 이동 {'OK' if jumped else 'FAIL'} · scroll {before['scrollY']}→{after['scrollY']} · "
            f"카드 top={after.get('top')}(헤더 {after.get('headBottom')}) · 포커스 {after.get('active')} · "
            f"새 창 {row['new_page_opened']} · hash {after.get('hash')}"
        )
        print(f"     CTA: {cta}")

        out_dir.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(out_dir / f"{label}-jump-{i + 1}.png"))

    page.evaluate("() => window.scrollTo(0, 0)")
    page.wait_for_timeout(300)
    page.screenshot(path=str(out_dir / f"{label}-deals-top.png"))
    page.screenshot(path=str(out_dir / f"{label}-deals-full.png"), full_page=True)
    overflow = page.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
    print(f"[{label}] 가로 넘침: {overflow['sw']}px / 뷰포트 {overflow['iw']}px")
    imgs = page.evaluate(
        "() => [...document.images].map(i => ({src: i.currentSrc || i.src, w: i.naturalWidth, complete: i.complete}))"
    )
    broken = [i for i in imgs if i["complete"] and i["w"] == 0]
    print(f"[{label}] 이미지 {len(imgs)}장 · 깨짐 {len(broken)}장")
    return {"links": links, "rows": rows, "overflow": overflow, "images": len(imgs), "broken": broken}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8771)
    ap.add_argument("--url", default="")
    ap.add_argument("--out", default="shots/deal-jump")
    args = ap.parse_args()

    httpd = None
    if args.url:
        url = args.url if args.url.endswith("/") else args.url + "/"
    else:
        httpd = serve(args.port)
        url = f"http://127.0.0.1:{args.port}/"
    out_dir = ROOT / args.out
    errors = []
    result = {"url": url}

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
        page.on("console", lambda m: errors.append(f"mobile console:{m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(f"mobile pageerror:{e}"))
        page.goto(url + "#deals", wait_until="networkidle")
        result["mobile"] = run(page, ctx, "mobile-390", out_dir, errors)
        ctx.close()

        ctx2 = browser.new_context(viewport={"width": 1280, "height": 1000}, device_scale_factor=1)
        page2 = ctx2.new_page()
        page2.on("console", lambda m: errors.append(f"desktop console:{m.text}") if m.type == "error" else None)
        page2.on("pageerror", lambda e: errors.append(f"desktop pageerror:{e}"))
        page2.goto(url + "#deals", wait_until="networkidle")
        result["desktop"] = run(page2, ctx2, "desktop-1280", out_dir, errors)
        ctx2.close()
        browser.close()

    if httpd:
        httpd.shutdown()

    all_ok = all(r["jump_ok"] and not r["new_page_opened"] for side in ("mobile", "desktop") for r in result[side]["rows"])
    result["all_jump_ok"] = all_ok
    result["errors"] = errors
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "verification.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print("\n전체 이동 확인:", "OK" if all_ok else "FAIL")
    print("콘솔 오류:", errors if errors else "없음")
    print("결과:", out_dir / "verification.json")


if __name__ == "__main__":
    main()
