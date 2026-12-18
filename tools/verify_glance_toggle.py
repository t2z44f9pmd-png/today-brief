#!/usr/bin/env python3
"""한눈에 보기 '전체 보기 (총 N건) / 접기' 접기·펼치기 점검.

① 기본(접힘): 위 6개만 보이고 버튼 문구가 '전체 보기 (총 N건)'인지
② 버튼 클릭 후(펼침): N개 전부 보이고 버튼이 '접기'로 바뀌는지
③ 접힌 상태 1~6번, 펼친 상태 7번~끝 항목 클릭이 해당 할인 카드로 스크롤되는지
④ 다시 '접기'를 누르면 6개로 돌아가는지 ⑤ 콘솔 오류·가로 넘침·이미지 깨짐

사용: python3 tools/verify_glance_toggle.py [--url https://.../today-brief/] [--out shots/glance-toggle]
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

STATE = """() => {
  const nav = document.getElementById('deal-glance');
  const lis = [...nav.querySelectorAll('ol > li')];
  const visible = lis.filter(li => li.getBoundingClientRect().height > 0);
  const btn = nav.querySelector('.glance-toggle');
  const nums = lis.map(li => {
    const a = li.querySelector('a');
    if (!a) return '';
    const cs = getComputedStyle(a, '::before');
    return cs.content.replace(/"/g, '');
  });
  return {
    total: lis.length,
    visible: visible.length,
    numbers: nums,
    collapsedClass: nav.classList.contains('is-collapsed'),
    btnText: btn ? btn.innerText.replace(/\\s+/g, ' ').trim() : null,
    ariaExpanded: btn ? btn.getAttribute('aria-expanded') : null,
    ariaControls: btn ? btn.getAttribute('aria-controls') : null,
    items: lis.map(li => li.querySelector('a').innerText.replace(/\\s+/g, ' ').trim()),
  };
}"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve(port):
    handler = functools.partial(Quiet, directory=str(ROOT))
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", port), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def settle(page, timeout_ms=2500):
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


def jump_check(page, index):
    link = page.locator("#deal-glance a").nth(index)
    target_id = link.get_attribute("href").lstrip("#")
    page.evaluate("() => window.scrollTo(0, 0)")
    page.wait_for_timeout(250)
    before = page.evaluate("() => Math.round(window.scrollY)")
    link.click()
    page.wait_for_timeout(400)
    settle(page)
    page.wait_for_timeout(250)
    after = page.evaluate(
        """(id) => {
          const el = document.getElementById(id);
          const r = el.getBoundingClientRect();
          const head = document.querySelector('.topbar').getBoundingClientRect();
          return {top: Math.round(r.top), headBottom: Math.round(head.bottom),
                  inView: r.top < window.innerHeight && r.bottom > 0,
                  scrollY: Math.round(window.scrollY),
                  focused: document.activeElement ? document.activeElement.id : ''};
        }""",
        target_id,
    )
    ok = (
        after["inView"]
        and after["scrollY"] > before
        and abs(after["top"] - after["headBottom"]) < 90
    )
    return {"index": index + 1, "target": target_id, "before": before, "after": after, "ok": ok}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8773)
    ap.add_argument("--url", default="")
    ap.add_argument("--out", default="shots/glance-toggle")
    args = ap.parse_args()

    httpd = None
    if args.url:
        url = args.url if args.url.endswith("/") else args.url + "/"
    else:
        httpd = serve(args.port)
        url = f"http://127.0.0.1:{args.port}/"
    out_dir = ROOT / args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    errors = []
    report = {"url": url}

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
        page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
        page.goto(url, wait_until="networkidle")
        page.wait_for_selector("#deal-glance a", timeout=20000)
        page.wait_for_timeout(900)

        collapsed = page.evaluate(STATE)
        report["collapsed"] = collapsed
        print(
            f"[접힘] 전체 {collapsed['total']}개 중 보이는 항목 {collapsed['visible']}개 · "
            f"버튼 '{collapsed['btnText']}' aria-expanded={collapsed['ariaExpanded']}"
        )
        print(f"  번호: {', '.join(collapsed['numbers'])}")
        nav = page.locator("#deal-glance")
        nav.scroll_into_view_if_needed()
        page.wait_for_timeout(300)
        page.screenshot(path=str(out_dir / "390-1-collapsed.png"))
        nav.screenshot(path=str(out_dir / "390-1-collapsed-card.png"))

        # 접힌 상태에서 1 · 3 · 6번 클릭 이동
        report["jumps_collapsed"] = []
        for idx in (0, 2, 5):
            r = jump_check(page, idx)
            report["jumps_collapsed"].append(r)
            print(f"  접힘 {r['index']}번 클릭 → {'OK' if r['ok'] else 'FAIL'} ({r['target']}, scroll {r['before']}→{r['after']['scrollY']})")

        # 펼치기
        page.evaluate("() => window.scrollTo(0, 0)")
        page.wait_for_timeout(250)
        nav.scroll_into_view_if_needed()
        page.locator("#deal-glance .glance-toggle").click()
        page.wait_for_timeout(450)
        expanded = page.evaluate(STATE)
        report["expanded"] = expanded
        print(
            f"[펼침] 보이는 항목 {expanded['visible']}개 · 버튼 '{expanded['btnText']}' "
            f"aria-expanded={expanded['ariaExpanded']}"
        )
        print(f"  번호: {', '.join(expanded['numbers'])}")
        nav.scroll_into_view_if_needed()
        page.wait_for_timeout(300)
        page.screenshot(path=str(out_dir / "390-2-expanded.png"))
        nav.screenshot(path=str(out_dir / "390-2-expanded-card.png"))

        # 펼친 상태에서 7번 · 9번 · 마지막 항목 클릭 이동
        report["jumps_expanded"] = []
        total = expanded["total"]
        for idx in (6, 8, total - 1):
            if idx >= total:
                continue
            r = jump_check(page, idx)
            report["jumps_expanded"].append(r)
            print(f"  펼침 {r['index']}번 클릭 → {'OK' if r['ok'] else 'FAIL'} ({r['target']}, scroll {r['before']}→{r['after']['scrollY']})")

        # 다시 접기
        page.evaluate("() => window.scrollTo(0, 0)")
        page.wait_for_timeout(250)
        nav.scroll_into_view_if_needed()
        page.locator("#deal-glance .glance-toggle").click()
        page.wait_for_timeout(450)
        recollapsed = page.evaluate(STATE)
        report["recollapsed"] = recollapsed
        print(
            f"[다시 접힘] 보이는 항목 {recollapsed['visible']}개 · 버튼 '{recollapsed['btnText']}' "
            f"aria-expanded={recollapsed['ariaExpanded']}"
        )

        overflow = page.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
        imgs = page.evaluate(
            "() => [...document.images].map(i => ({src: i.currentSrc || i.src, w: i.naturalWidth, complete: i.complete}))"
        )
        broken = [i for i in imgs if i["complete"] and i["w"] == 0]
        report["overflow"] = overflow
        report["images"] = {"count": len(imgs), "broken": broken}
        print(f"[가로 넘침] scrollWidth {overflow['sw']}px / viewport {overflow['iw']}px")
        print(f"[이미지] {len(imgs)}장 · 깨짐 {len(broken)}장")

        # 뉴스 탭 — 4건이면 접기 버튼이 없어야 함
        page.click("#tab-news")
        page.wait_for_timeout(600)
        news = page.evaluate(
            """() => {
              const nav = document.getElementById('glance');
              const btn = nav.querySelector('.glance-toggle');
              return {items: nav.querySelectorAll('ol > li').length,
                      btn: btn ? btn.innerText.replace(/\\s+/g,' ').trim() : null,
                      hidden: nav.hidden};
            }"""
        )
        report["news"] = news
        print(f"[뉴스 탭] 항목 {news['items']}건 · 접기 버튼 {news['btn'] or '없음'}")
        page.screenshot(path=str(out_dir / "390-3-news.png"))

        report["console_errors"] = errors
        print(f"[콘솔 오류] {len(errors)}건")
        for e in errors:
            print("  ·", e)

        browser.close()

    if httpd:
        httpd.shutdown()
    (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n저장: {out_dir}")


if __name__ == "__main__":
    main()
