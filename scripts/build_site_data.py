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

# 검증 할인 페이지 상단 안내 문구(2026-12-18 사장님 지시: 이 한 문장으로 고정).
# 할인 JSON의 policy 값을 바꿔도 빌드 결과는 항상 이 문장을 씁니다.
DEAL_POLICY = "공식 페이지·공식 보도자료에서 기간·혜택·조건을 직접 확인한 건만 게시합니다."

# 카드뉴스 배경 이미지가 들어 있는 폴더 이름(날짜별). 예전/새 이름을 모두 봅니다.
CARDNEWS_IMAGE_DIRS = (
    "{date}-v2-bright",
    "{date}-bright",
    "{date}-v2-dark",
    "{date}-dark",
)

# 할인 카드에 쓸 수 있는 공용 이미지 보관함(로고·인물 얼굴 없는 AI 생성 배경만).
LIBRARY = SITE_ROOT / "assets" / "images" / "library"
LIBRARY_URL = "assets/images/library/"

# 할인 항목에 image 가 없을 때 상호·제목 글자로 골라 쓰는 기본 이미지(fallback).
DEAL_IMAGE_KEYWORDS: list[tuple[tuple[str, ...], str]] = [
    (("케이크", "홀리데이", "생일"), "cake-strawberry.jpg"),
    (("빵", "베이커리", "파리바게뜨", "뚜레쥬르", "제과"), "bakery-bread.jpg"),
    (("버거", "햄버거", "와퍼"), "burger.jpg"),
    (("피자",), "pizza.jpg"),
    (("커피", "카페", "달달", "아메리카노", "스타벅스", "메가커피", "이디야", "투썸"), "cafe-coffee.jpg"),
    (("놀이공원", "테마파크", "롯데월드", "에버랜드", "서울랜드", "아쿠아리움", "서울스카이"), "themepark-ferris.jpg"),
    (("화장품", "뷰티", "코스메틱", "스킨케어", "아모레", "올리브영"), "beauty-cosmetics.jpg"),
    (("아웃도어", "등산", "패딩", "다운", "재킷", "의류", "패션", "네파", "노스페이스"), "outdoor-jacket.jpg"),
    (("선물", "기프트", "연말", "크리스마스"), "gift-box.jpg"),
    (("배달", "포장", "테이크아웃", "takeout"), "takeout-bag.jpg"),
    (("마트", "쇼핑", "편의점", "이커머스", "온라인몰", "몰"), "shopping-cart.jpg"),
    (("휴대폰", "요금제", "멤버십", "통신", "앱"), "phone-app.jpg"),
]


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


def soft_line(text: str) -> str:
    """카드뉴스의 줄바꿈(\n)을 살려 두 줄로 나눠 쓸 수 있게 합니다.

    카드뉴스 제목은 두 줄로 디자인된 경우가 많아, 사이트에서도 같은 곳에서
    줄을 바꾸면 모바일에서 마지막 한 단어만 남는 어색한 줄바꿈을 피할 수 있습니다.
    """
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in (text or "").split("\n")]
    return "\n".join([ln for ln in lines if ln])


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


def find_cardnews_image(date: str, image_name: str) -> Path | None:
    """카드뉴스 배경 이미지 파일을 날짜 폴더 이름이 달라도 찾아냅니다."""
    for tpl in CARDNEWS_IMAGE_DIRS:
        src = CARDNEWS / "assets" / tpl.format(date=date) / image_name
        if src.exists():
            return src
    return None


def deal_image(deal: dict, date: str, img_dir: Path) -> str | None:
    """할인 항목의 대표 이미지 경로.

    우선순위
      1) deal["image"] — 사이트 기준 경로(이미 준비된 파일)
      2) deal["image_source"] — 보관함 파일 이름 또는 워크스페이스 경로 → 사이트로 복사
      3) 상호·제목 글자로 보관함 이미지 자동 선택(fallback)
      4) 없으면 이미지 없이 게시(레이아웃은 그대로)
    """
    ready = (deal.get("image") or "").strip()
    if ready and (SITE_ROOT / ready).exists():
        return ready

    source = (deal.get("image_source") or "").strip()
    if source:
        src = None
        if "/" in source:
            for base in (SITE_ROOT, WORKSPACE, CARDNEWS.parent):
                cand = base / source
                if cand.exists():
                    src = cand
                    break
        else:
            cand = LIBRARY / source
            if cand.exists():
                # 보관함에 있는 파일은 복사 없이 그대로 연결
                return LIBRARY_URL + source
        if src:
            dest = img_dir / f"deal-{slug(deal.get('id') or deal.get('title') or 'deal')}.jpg"
            if prepare_hero(src, dest):
                return str(dest.relative_to(SITE_ROOT))

    haystack = " ".join(
        str(x)
        for x in (
            deal.get("store"),
            deal.get("brand_line"),
            deal.get("title"),
            deal.get("why"),
        )
        if x
    )
    for words, name in DEAL_IMAGE_KEYWORDS:
        if any(w in haystack for w in words) and (LIBRARY / name).exists():
            return LIBRARY_URL + name
    return None


def load_cardnews(date: str) -> dict:
    for name in (f"{date}-v2.json", f"{date}.json"):
        data = read_json(CARDNEWS / "data" / name)
        if data:
            return data
    raise SystemExit(
        f"[중단] 카드뉴스 원본이 없습니다: {CARDNEWS/'data'}/{date}-v2.json\n"
        "  → 그날 뉴스를 먼저 검증·작성해야 합니다. 없는 날은 억지로 채우지 않습니다."
    )


# 인스타 카드뉴스 마지막 장에 붙는 안내 카드(팔로우 + 댓글 '모음' → DM)는 인스타 게시물
# 전용 문구입니다. today-brief('오늘의 뉴스')에는 할인·DM 안내가 섞이지 않도록
# 카드뉴스 JSON을 읽는 단계에서 이런 카드·문장을 자동으로 걸러냅니다(2026-12-18 지시).
DM_CARD_PATTERNS = (
    re.compile(r"\bFOLLOW\b", re.IGNORECASE),
    re.compile(r"\bDM\b", re.IGNORECASE),
    re.compile(r"팔로우"),
    re.compile(r"댓글[^\n]{0,10}['‘’\"]?모음"),
    re.compile(r"모음['‘’\"]?\s*(?:남기|을 남기)"),
    re.compile(r"할인\s*정보\s*보내"),
)


def is_dm_text(text: str) -> bool:
    """인스타 전용 팔로우·댓글 '모음'→DM 안내 문구인지."""
    t = text or ""
    return any(p.search(t) for p in DM_CARD_PATTERNS)


def card_texts(card: dict) -> list[str]:
    bits: list[str] = []
    for key in ("kicker", "headline", "sub", "topic"):
        v = card.get(key)
        if isinstance(v, str):
            bits.append(v)
    for key in ("body", "bullets"):
        v = card.get(key)
        if isinstance(v, list):
            bits.extend(str(x) for x in v if x)
    return bits


def is_dm_card(card: dict) -> bool:
    """인스타 전용 마무리 안내 카드(FOLLOW + DM / 댓글에 '모음'→DM)인지."""
    return any(is_dm_text(t) for t in card_texts(card))


def build_news(cardnews: dict, overrides: dict, date: str) -> list[dict]:
    news: list[dict] = []
    img_dir = SITE_ROOT / "images" / date
    sets = list(cardnews.get("sets", []))
    # 최신 회차 우선 정렬(2026-12-18 18:01 지시): 카드뉴스 세트에 "round"(예: '2026-12-19 05:55')가
    # 적혀 있으면 늦은 회차가 맨 위로 오게 내림차순 정렬합니다. 같은 회차 안에서는
    # 데이터에 적힌 순서를 그대로 지킵니다(파이썬 정렬은 안정 정렬).
    if any(s.get("round") for s in sets):
        sets = sorted(sets, key=lambda s: s.get("round") or "", reverse=True)
    for idx, s in enumerate(sets):
        ov = (overrides.get("news") or {}).get(s.get("id"), {})
        cards = s.get("cards") or []
        hook = cards[0] if cards else {}
        source = s.get("primary_source") or {}
        if not source.get("url"):
            print(f"  ! {s.get('id')} 원문 URL 없음 → 게시 제외", file=sys.stderr)
            continue

        # 포인트 카드 → 포인트 (인스타 전용 DM 안내 카드·문장은 건너뜀)
        points = []
        for c in cards[1:]:
            if c.get("kind") != "point" or is_dm_card(c):
                continue
            body_lines = [
                one_line(b) for b in c.get("body") or [] if str(b or "").strip() and not is_dm_text(str(b))
            ]
            if not body_lines:
                continue
            points.append(
                {
                    "label": one_line(c.get("kicker", "")).replace("POINT ", "포인트 "),
                    "title": soft_line(c.get("headline", "")),
                    # 카드뉴스의 body는 줄별 문장이라, 웹에서는 "·"로 이어 한 문단으로 읽히게 합니다.
                    # (그냥 공백으로 붙이면 문장 경계가 사라져 모바일에서 읽기 어려움)
                    # 구분점 앞은 줄바꿈 없는 공백(NBSP)으로 붙여, 좁은 화면에서 "·"가
                    # 줄 맨 앞으로 떨어지지 않게 합니다.
                    "text": "\u00a0· ".join(body_lines),
                }
            )
        summary = next(
            (c for c in cards if c.get("kind") == "summary" and not is_dm_card(c)), {}
        )
        tips = [
            one_line(b) for b in summary.get("bullets") or [] if str(b or "").strip() and not is_dm_text(str(b))
        ]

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
            # 1) 사이트 안에 이미 있는 이미지를 그대로 쓰는 경우(assets/... , images/...)
            if "/" in image_name and (SITE_ROOT / image_name).exists():
                image_rel = image_name
            else:
                # 2) 카드뉴스 배경 이미지(로고·인물 얼굴 없음) → 사이트용 1000px JPEG로
                src = find_cardnews_image(date, image_name)
                if src:
                    stem = slug(Path(image_name).stem)
                    if not stem.startswith(str(s.get("id"))):
                        stem = f"{s.get('id')}-{stem}"
                    dest = img_dir / f"{stem}.jpg"
                    if prepare_hero(src, dest):
                        image_rel = str(dest.relative_to(SITE_ROOT))
                else:
                    print(
                        f"  ! {s.get('id')} 이미지 없음({image_name}) → 이미지 없이 게시",
                        file=sys.stderr,
                    )
        if idx == 0 and image_rel:
            prepare_og(SITE_ROOT / image_rel, SITE_ROOT / "images" / "og.jpg")

        news.append(
            {
                "id": s.get("id"),
                "round": s.get("round", ""),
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
            "policy": DEAL_POLICY,
            "message": "오늘은 기간·조건까지 확인된 공식 할인을 찾지 못했습니다. 확인되지 않은 할인은 올리지 않습니다.",
        }
    img_dir = SITE_ROOT / "images" / date
    deals = []
    for d in data.get("deals", []):
        if not d.get("link"):
            print(f"  ! 할인 {d.get('id')} 공식 링크 없음 → 제외", file=sys.stderr)
            continue
        d = dict(d)
        # 공개 데이터(posts.json)에는 화면에 쓰는 값만 내보냅니다.
        # 검증 증거(evidence·page·http)와 내부 작업 메모(affiliate.note)는 원본 deal JSON에만 둡니다.
        verified = d.get("verified")
        if isinstance(verified, dict):
            d["verified"] = {"at": verified.get("at", "")} if verified.get("at") else {}
        affiliate = d.get("affiliate")
        if isinstance(affiliate, dict):
            d["affiliate"] = {
                key: affiliate.get(key)
                for key in ("provider", "url", "cta_label", "disclosure")
                if key in affiliate
            }
        d["image"] = deal_image(d, date, img_dir)
        if d["image"] and not d.get("image_alt"):
            d["image_alt"] = one_line(d.get("title") or d.get("store") or "")
        deals.append(d)
    meta = {
        "status": "ok" if deals else "empty",
        "checked_at": data.get("checked_at", ""),
        "policy": DEAL_POLICY,
        "message": "" if deals else "오늘 확인된 할인이 없습니다.",
    }
    return deals, meta


def write_feed(posts: dict) -> None:
    """RSS 2.0 — 한 페이지 사이트라도 구독·수집이 가능하도록 날짜별 1건."""
    site = posts.get("site") or {}
    base = site.get("base_url", "https://t2z44f9pmd-png.github.io/today-brief/")
    brand = site.get("brand", "오늘의 검증체크")
    desc = site.get("description", "")
    items = []
    for d in posts.get("days", []):
        headlines = [n.get("headline", "") for n in d.get("news", [])]
        body = [d.get("intro", "")] + ["· " + h for h in headlines if h]
        deals = d.get("deals") or []
        if deals:
            deal_lines = []
            for x in deals:
                # 제목·혜택에 든 표시용 줄바꿈(\n)은 RSS 한 줄 설명에서는 공백으로 펴서 씁니다.
                bits = [x.get("store", ""), one_line(x.get("title", "")), one_line(x.get("benefit", ""))]
                line = "· " + " ".join(b for b in bits if b)
                if x.get("period"):
                    line += f" ({x['period']})"
                deal_lines.append(line)
            body += ["", "오늘의 검증 할인"] + deal_lines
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
        or "오늘 원문으로 확인한 소식을 간결하게 정리했습니다.",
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
    posts.setdefault("site", {}).setdefault("brand", "오늘의 검증체크")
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
