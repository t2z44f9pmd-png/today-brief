#!/usr/bin/env python3
"""오늘의 브리핑 — 사이트 데이터 빌더.

매일 아침 카드뉴스 데이터(projects/insta-cardnews)에서 뉴스를, 검증된 할인
목록(data/deals/<날짜>.json)에서 할인을 읽어 사이트가 바로 쓰는
data/posts.json 하나로 합칩니다. 이미지는 1000px JPEG로 줄여 images/<날짜>/에 넣습니다.

사용 예:
    python3 scripts/build_site_data.py --date 2026-12-15
    python3 scripts/build_site_data.py            # 오늘(KST)

원칙:
- 원문 출처 URL이 없는 뉴스는 게시하지 않습니다(가짜·추측 금지).
- 할인은 data/deals/<날짜>.json 에 사람이 확인해 적은 것만 게시합니다.
  파일이 없으면 그날은 "검증된 할인 없음"으로 정직하게 비워 둡니다.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import sys
from pathlib import Path

SITE_ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = SITE_ROOT.parents[1]
CARDNEWS = Path(os.environ.get("CARDNEWS_DIR", WORKSPACE / "projects" / "insta-cardnews"))

DEFAULT_IMAGES = ["set1-cover.png", "set2-desk.png", "set3-phone.png"]
KEEP_DAYS = 40
HERO_WIDTH = 1000
OG_SIZE = (1200, 630)


def kst_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))


def read_json(path: Path) -> dict | None:
    if not path.exists():
        return None
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    tmp.replace(path)


def one_line(text: str) -> str:
    return re.sub(r"\s*\\n\s*", " ", (text or "").replace("\n", " ")).strip()


def date_label(iso: str) -> str:
    d = dt.date.fromisoformat(iso)
    wd = "월화수목금토일"[d.weekday()]
    return f"{d.year}년 {d.month}월 {d.day}일 {wd}요일"


def slug(text: str) -> str:
    s = re.sub(r"[^0-9a-zA-Z가-힣]+", "-", text).strip("-")
    return s[:40] or "image"


def prepare_hero(src: Path, dest: Path, width: int = HERO_WIDTH) -> bool:
    """큰 PNG를 가로 width JPEG로 줄여 저장. PIL이 없으면 원본 복사."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        from PIL import Image  # noqa: WPS433
    except Exception:
        if src.exists():
            shutil.copyfile(src, dest.with_suffix(src.suffix))
        return src.exists()
    if not src.exists():
        return False
    with Image.open(src) as im:
        im = im.convert("RGB")
        if im.width > width:
            h = round(im.height * width / im.width)
            im = im.resize((width, h), Image.LANCZOS)
        im.save(dest, "JPEG", quality=82, optimize=True, progressive=True)
    return True


def prepare_og(src: Path, dest: Path) -> bool:
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        from PIL import Image
    except Exception:
        return False
    if not src.exists():
        return False
    with Image.open(src) as im:
        im = im.convert("RGB")
        target_ratio = OG_SIZE[0] / OG_SIZE[1]
        ratio = im.width / im.height
        if ratio > target_ratio:
            new_w = round(im.height * target_ratio)
            left = (im.width - new_w) // 2
            im = im.crop((left, 0, left + new_w, im.height))
        else:
            new_h = round(im.width / target_ratio)
            top = max(0, (im.height - new_h) // 3)
            im = im.crop((0, top, im.width, top + new_h))
        im = im.resize(OG_SIZE, Image.LANCZOS)
        im.save(dest, "JPEG", quality=84, optimize=True, progressive=True)
    return True


def load_cardnews(date: str) -> dict:
    for name in (f"{date}-v2.json", f"{date}.json"):
        data = read_json(CARDNEWS / "data" / name)
        if data:
            return data
    raise SystemExit(
        f"[중단] 카드뉴스 원본이 없습니다: {CARDNEWS/'data'}/{date}-v2.json\n"
        "  → 그날 뉴스를 먼저 검증·작성해야 합니다. 없는 날은 억지로 채우지 않습니다."
    )


def build_news(cardnews: dict, overrides: dict, date: str) -> list[dict]:
    news: list[dict] = []
    img_dir = SITE_ROOT / "images" / date
    for idx, s in enumerate(cardnews.get("sets", [])):
        ov = (overrides.get("news") or {}).get(s.get("id"), {})
        cards = s.get("cards") or []
        hook = cards[0] if cards else {}
        source = s.get("primary_source") or {}
        if not source.get("url"):
            print(f"  ! {s.get('id')} 원문 URL 없음 → 게시 제외", file=sys.stderr)
            continue

        # 포인트 카드 → 포인트 3개
        points = []
        for c in cards[1:]:
            if c.get("kind") != "point":
                continue
            points.append(
                {
                    "label": one_line(c.get("kicker", "")).replace("POINT ", "포인트 "),
                    "title": one_line(c.get("headline", "")),
                    "text": " ".join(one_line(b) for b in c.get("body") or []),
                }
            )
        summary = next((c for c in cards if c.get("kind") == "summary"), {})
        tips = [one_line(b) for b in summary.get("bullets") or []]

        # 웹용 문장이 있으면 그것을 우선 (카드뉴스는 짧은 문장이라 그대로는 어색함)
        if ov.get("points"):
            points = ov["points"]
        if ov.get("tips"):
            tips = ov["tips"]

        image_name = ov.get("image_source") or (
            DEFAULT_IMAGES[idx] if idx < len(DEFAULT_IMAGES) else None
        )
        image_rel = None
        if image_name:
            src = CARDNEWS / "assets" / f"{date}-v2-bright" / image_name
            if not src.exists():
                src = CARDNEWS / "assets" / f"{date}-v2-dark" / image_name
            stem = slug(Path(image_name).stem)
            if not stem.startswith(str(s.get("id"))):
                stem = f"{s.get('id')}-{stem}"
            dest = img_dir / f"{stem}.jpg"
            if prepare_hero(src, dest):
                image_rel = str(dest.relative_to(SITE_ROOT))
        if idx == 0 and image_rel:
            prepare_og(SITE_ROOT / image_rel, SITE_ROOT / "images" / "og.jpg")

        news.append(
            {
                "id": s.get("id"),
                "category": s.get("category", ""),
                "accent": (s.get("visual") or {}).get("accent", "#D9492F"),
                "headline": one_line(ov.get("headline") or hook.get("headline", s.get("topic", ""))),
                "sub": one_line(ov.get("sub") or hook.get("sub", "")),
                "image": image_rel,
                "image_alt": ov.get("image_alt") or one_line(hook.get("headline", "")),
                "lead": ov.get("lead") or one_line(hook.get("sub", "")),
                "points": points,
                "tips": tips,
                "source": {
                    "media": source.get("media", ""),
                    "title": one_line(source.get("title", "")),
                    "url": source.get("url", ""),
                    "published": source.get("published", ""),
                    "extra": ov.get("source_extra", source.get("extra", "")),
                },
            }
        )
    return news


def build_deals(date: str) -> tuple[list[dict], dict]:
    data = read_json(SITE_ROOT / "data" / "deals" / f"{date}.json")
    if not data:
        return [], {
            "status": "empty",
            "message": "오늘은 기간·조건까지 확인된 공식 할인을 찾지 못했습니다. 확인되지 않은 할인은 올리지 않습니다.",
        }
    deals = []
    for d in data.get("deals", []):
        if not d.get("link"):
            print(f"  ! 할인 {d.get('id')} 공식 링크 없음 → 제외", file=sys.stderr)
            continue
        deals.append(d)
    meta = {
        "status": "ok" if deals else "empty",
        "checked_at": data.get("checked_at", ""),
        "policy": data.get("policy", ""),
        "message": "" if deals else "오늘 확인된 할인이 없습니다.",
    }
    return deals, meta


def write_feed(posts: dict) -> None:
    """RSS 2.0 — 한 페이지 사이트라도 구독·수집이 가능하도록 날짜별 1건."""
    site = posts.get("site") or {}
    base = site.get("base_url", "https://t2z44f9pmd-png.github.io/today-brief/")
    brand = site.get("brand", "오늘의 팩트체크")
    desc = site.get("description", "")
    items = []
    for d in posts.get("days", []):
        headlines = [n.get("headline", "") for n in d.get("news", [])]
        body = [d.get("intro", "")] + ["· " + h for h in headlines if h]
        deals = d.get("deals") or []
        if deals:
            body += ["", "오늘의 검증 할인"] + [
                f"· {x.get('store','')} {x.get('title','')} ({x.get('period','')})" for x in deals
            ]
        pub = f"{d.get('date','')}T06:30:00+09:00"
        items.append(
            "    <item>\n"
            f"      <title>{_xml(d.get('date_label','') + ' — ' + (headlines[0] if headlines else brand))}</title>\n"
            f"      <link>{_xml(base)}</link>\n"
            f"      <guid isPermaLink=\"false\">{_xml('today-brief-' + d.get('date',''))}</guid>\n"
            f"      <pubDate>{_rfc822(d.get('date',''))}</pubDate>\n"
            f"      <description>{_xml(chr(10).join(body))}</description>\n"
            "    </item>"
        )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n'
        "  <channel>\n"
        f"    <title>{_xml(brand)}</title>\n"
        f"    <link>{_xml(base)}</link>\n"
        f"    <description>{_xml(desc)}</description>\n"
        "    <language>ko-KR</language>\n"
        f"    <atom:link href=\"{_xml(base + 'feed.xml')}\" rel=\"self\" type=\"application/rss+xml\"/>\n"
        + "\n".join(items)
        + "\n  </channel>\n</rss>\n"
    )
    (SITE_ROOT / "feed.xml").write_text(xml, encoding="utf-8")

    latest = posts["days"][0]["date"] if posts.get("days") else ""
    sitemap = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"  <url><loc>{_xml(base)}</loc>"
        + (f"<lastmod>{latest}</lastmod>" if latest else "")
        + "<changefreq>daily</changefreq><priority>1.0</priority></url>\n"
        "</urlset>\n"
    )
    (SITE_ROOT / "sitemap.xml").write_text(sitemap, encoding="utf-8")


def _xml(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _rfc822(iso: str) -> str:
    try:
        d = dt.datetime.fromisoformat(iso + "T06:30:00+09:00")
    except ValueError:
        d = kst_now()
    return d.strftime("%a, %d %b %Y %H:%M:%S %z")


def main() -> int:
    ap = argparse.ArgumentParser(description="오늘의 브리핑 데이터 빌드")
    ap.add_argument("--date", default=None, help="YYYY-MM-DD (기본: 오늘 KST)")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    now = kst_now()
    date = args.date or now.strftime("%Y-%m-%d")
    dt.date.fromisoformat(date)  # 형식 검증

    cardnews = load_cardnews(date)
    overrides = read_json(SITE_ROOT / "data" / "overrides" / f"{date}.json") or {}
    news = build_news(cardnews, overrides, date)
    deals, deal_meta = build_deals(date)

    if not news:
        raise SystemExit("[중단] 원문 출처가 확인된 뉴스가 0건입니다. 빈 날은 게시하지 않습니다.")

    day = {
        "date": date,
        "date_label": date_label(date),
        "reference_time": cardnews.get("reference_time", ""),
        "checked_at": now.strftime("%Y-%m-%d %H:%M KST"),
        "intro": overrides.get("intro")
        or "오늘 아침 원문으로 확인한 소식과, 기간·조건까지 확인한 할인입니다.",
        "news": news,
        "deals": deals,
        "deal_meta": deal_meta,
    }

    posts_path = SITE_ROOT / "data" / "posts.json"
    posts = read_json(posts_path) or {"site": {}, "updated_at": "", "days": []}
    days = [d for d in posts.get("days", []) if d.get("date") != date]
    days.append(day)
    days.sort(key=lambda d: d.get("date", ""), reverse=True)
    posts["days"] = days[:KEEP_DAYS]
    posts["updated_at"] = now.strftime("%Y-%m-%d %H:%M KST")
    posts.setdefault("site", {}).setdefault("brand", "오늘의 팩트체크")
    write_json(posts_path, posts)
    write_feed(posts)

    if not args.quiet:
        print(f"[완료] {date} — 뉴스 {len(news)}건 · 할인 {len(deals)}건")
        for n in news:
            print(f"  · {n['category']}: {n['headline']}")
        for d in deals:
            print(f"  · {d['store']}: {d['title']} ({d.get('period')})")
        print(f"  데이터: {posts_path.relative_to(WORKSPACE)} (총 {len(posts['days'])}일치)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
