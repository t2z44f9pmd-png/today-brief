#!/usr/bin/env python3
"""모바일 390px에서 텍스트 요소가 어디서 줄바꿈되는지 줄 단위로 출력합니다.

사용: python3 tools/linecheck.py [--base http://127.0.0.1:8765/]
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

JS = r"""
(sel) => {
  const out = [];
  document.querySelectorAll(sel).forEach((el, i) => {
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    let node;
    const lines = [];
    let cur = null;
    while ((node = walker.nextNode())) {
      const text = node.nodeValue;
      if (!text || !text.trim()) continue;
      const range = document.createRange();
      for (let c = 0; c < text.length; c++) {
        range.setStart(node, c);
        range.setEnd(node, c + 1);
        const r = range.getBoundingClientRect();
        if (!r.width && !r.height) continue;
        const top = Math.round((r.top + r.bottom) / 2);
        if (!cur || Math.abs(cur.top - top) > 3) {
          cur = { top, text: "" };
          lines.push(cur);
        }
        cur.text += text[c];
      }
    }
    const rect = el.getBoundingClientRect();
    out.push({
      i,
      tag: el.tagName.toLowerCase(),
      cls: el.className || "",
      w: Math.round(rect.width),
      lines: lines.map((l) => l.text.replace(/\s+/g, " ").trim()),
    });
  });
  return out;
}
"""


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
    ap.add_argument("--port", type=int, default=8771)
    ap.add_argument("--width", type=int, default=390)
    args = ap.parse_args()

    httpd = serve(args.port)
    url = f"http://127.0.0.1:{args.port}/"
    errors = []

    selectors = [
        ".day-head h1",
        "#deal-policy",
        "#deal-meta",
        ".glance-deals h2",
        ".glance-deals .g-deal-line",
        ".glance-deals .g-deal-meta",
        ".deal-rate",
        ".deal-rate small",
        ".period",
        ".deal-store",
        ".deal-brand",
        ".deal-title",
        ".price",
        ".price-note",
        ".why",
        ".cond li",
        ".affiliate-disclosure .aff-text",
        ".cta-note",
        ".source .time",
        ".source .extra",
    ]

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME if Path(CHROME).exists() else None,
            args=["--no-sandbox", "--font-render-hinting=none"],
        )
        ctx = browser.new_context(
            viewport={"width": args.width, "height": 844},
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

        overflow = page.evaluate(
            "() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})"
        )
        print("가로 넘침:", overflow)

        for sel in selectors:
            rows = page.evaluate(JS, sel)
            if not rows:
                continue
            print(f"\n== {sel}")
            for r in rows:
                if len(r["lines"]) == 1:
                    continue
                print(f"  [{r['i']}] {r['cls']} w={r['w']}")
                for ln in r["lines"]:
                    print("     |", ln)

        ctx.close()
        browser.close()
    httpd.shutdown()
    print("\n콘솔 오류:", errors if errors else "없음")


if __name__ == "__main__":
    main()
