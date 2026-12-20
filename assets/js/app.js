/* 오늘의 검증체크 — data/posts.json 하나로 화면을 그립니다.
   뉴스·할인 모두 JSON만 고치면 반영되고, 광고·제휴 자리는 설정을 켜면 자동으로 열립니다. */

(function () {
  "use strict";

  var DATA_URL = "data/posts.json";
  var state = { data: null, date: null, tab: "deals" };

  var ICON_CHECK =
    '<svg viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="M3 8.5 6.2 11.7 13 4.8" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  var ICON_OUT =
    '<svg viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="M6 3.5h6.5V10M12.5 3.5 5.5 10.5" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/><path d="M11 9.5v3H3.5v-7H7" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  // 한눈에 보기에서 같은 페이지 아래 카드로 내려간다는 표시(새 창 이동이 아님).
  var ICON_DOWN =
    '<svg viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="M8 3v9.4M4 8.6 8 12.6l4-4" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>';

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function svg(span, markup) {
    var holder = el("span");
    holder.innerHTML = markup;
    span.appendChild(holder.firstChild);
    return span;
  }

  function $(id) {
    return document.getElementById(id);
  }

  /* 데이터에 들어 있는 줄바꿈(\n)을 <br>로 그립니다.
     카드뉴스에서 두 줄로 디자인된 제목을 모바일에서도 같은 자리에서 나눕니다. */
  function multiline(tag, className, text) {
    var node = el(tag, className);
    String(text || "")
      .split("\n")
      .forEach(function (line, idx) {
        if (idx) node.appendChild(document.createElement("br"));
        node.appendChild(document.createTextNode(line));
      });
    return node;
  }

  /* 줄바꿈 없는 공백(NBSP)으로 붙여 둘 말 묶음.
     예: "최대 7,000원 할인 + 포토카드 8종" → "최대 7,000원" / "할인" / "+ 포토카드" / "8종"
     좁은 모바일에서 그 줄을 넘칠 때 단어 중간이나 괄호 안에서 끊기지 않고,
     "최대 80%"처럼 앞말과 떨어지면 어색한 표현이 갈라지지 않게 합니다. */
  function keepTogether(text) {
    var NB = "\u00A0";
    var words = String(text || "")
      .split(/\s+/)
      .filter(function (w) {
        return w.length > 0;
      });
    var out = [];
    var i = 0;
    while (i < words.length) {
      var w = words[i];
      // 괄호 묶음: "(약 42% 할인)" 은 통째로 한 덩어리
      if (w.charAt(0) === "(" && w.indexOf(")") === -1) {
        var group = [w];
        i += 1;
        while (i < words.length) {
          group.push(words[i]);
          i += 1;
          if (group[group.length - 1].indexOf(")") !== -1) break;
        }
        out.push(group.join(NB));
        continue;
      }
      // "최대 80%", "총 100만원", "약 42%", "+ 포토카드" 처럼 앞/뒤 말에 붙는 표현
      if ((w === "최대" || w === "총" || w === "약" || w.charAt(0) === "+") && i + 1 < words.length) {
        out.push(w + NB + words[i + 1]);
        i += 2;
        continue;
      }
      out.push(w);
      i += 1;
    }
    return out.join(" ");
  }

  // 데이터의 줄바꿈(\n)은 그대로 두고, 각 줄 안의 말 묶음만 NBSP로 붙입니다.
  function keepLinesTogether(text) {
    return String(text || "")
      .split("\n")
      .map(keepTogether)
      .join("\n");
  }

  function fmtDate(iso) {
    if (!iso) return "";
    var parts = iso.split("-");
    if (parts.length !== 3) return iso;
    return (
      Number(parts[0]) + "년 " + Number(parts[1]) + "월 " + Number(parts[2]) + "일"
    );
  }

  var WEEKDAY_NAMES = ["일요일", "월요일", "화요일", "수요일", "목요일", "금요일", "토요일"];

  /* 날짜 + 요일 — 데이터의 date(YYYY-MM-DD)에서 요일을 계산합니다.
     (검증 할인·오늘의 뉴스 두 탭 상단 날짜 줄에 같이 씁니다) */
  function fmtDateWithWeekday(iso) {
    if (!iso) return null;
    var parts = String(iso).split("-");
    if (parts.length !== 3) return null;
    var y = Number(parts[0]);
    var m = Number(parts[1]);
    var d = Number(parts[2]);
    var dt = new Date(Date.UTC(y, m - 1, d));
    if (isNaN(dt.getTime())) return null;
    return {
      text: y + "년 " + m + "월 " + d + "일",
      weekday: WEEKDAY_NAMES[dt.getUTCDay()],
    };
  }

  function renderDateLine(node, iso) {
    if (!node) return;
    node.textContent = "";
    var p = fmtDateWithWeekday(iso);
    node.hidden = !p;
    if (!p) return;
    node.appendChild(document.createTextNode(p.text + " "));
    node.appendChild(el("span", "weekday", p.weekday));
  }

  function shortDate(iso) {
    if (!iso) return "";
    var parts = iso.split("-");
    if (parts.length !== 3) return iso;
    return Number(parts[1]) + "." + Number(parts[2]);
  }

  function dayOf(date) {
    var days = (state.data && state.data.days) || [];
    for (var i = 0; i < days.length; i += 1) {
      if (days[i].date === date) return days[i];
    }
    return null;
  }

  function currentDay() {
    return dayOf(state.date);
  }

  /* ── 광고 자리 ─────────────────────────────────────── */
  function adConfig() {
    var site = (state.data && state.data.site) || {};
    return (site.monetization && site.monetization.adsense) || {};
  }

  function ensureAdsenseScript(client) {
    if (document.querySelector("script[data-adsense]")) return;
    var s = document.createElement("script");
    s.async = true;
    s.setAttribute("data-adsense", "1");
    s.src =
      "https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=" +
      encodeURIComponent(client);
    s.crossOrigin = "anonymous";
    document.head.appendChild(s);
  }

  function mountAd(containerId, slotKey) {
    var box = $(containerId);
    if (!box) return;
    box.textContent = "";
    var cfg = adConfig();
    var slot = cfg.slots && cfg.slots[slotKey];
    if (!cfg.enabled || !cfg.client || !slot) return; // 아직 광고 없음 → 자리도 만들지 않음
    ensureAdsenseScript(cfg.client);
    var wrap = el("div", "ad-slot");
    var ins = document.createElement("ins");
    ins.className = "adsbygoogle";
    ins.style.display = "block";
    ins.setAttribute("data-ad-client", cfg.client);
    ins.setAttribute("data-ad-slot", slot);
    ins.setAttribute("data-ad-format", "auto");
    ins.setAttribute("data-full-width-responsive", "true");
    wrap.appendChild(ins);
    box.appendChild(wrap);
    try {
      (window.adsbygoogle = window.adsbygoogle || []).push({});
    } catch (e) {
      /* 광고 스크립트가 막혀도 본문은 그대로 보입니다 */
    }
  }

  /* ── 카드 대표 사진 ─────────────────────────────────── */
  function cardMedia(item, extraClass) {
    if (!item || !item.image) return null;
    var media = el("div", "card-media" + (extraClass ? " " + extraClass : ""));
    var img = document.createElement("img");
    img.src = item.image;
    img.alt = item.image_alt || "";
    // 할인 카드 사진은 화면 밖에 있어도 미리 불러옵니다.
    // (lazy로 두면 모바일 전체 화면 캡처·첫 진입 시 아래 카드 사진 영역이 비어 보임)
    if (extraClass && extraClass.indexOf("deal-media") !== -1) {
      img.loading = "eager";
      img.fetchPriority = "low";
      img.decoding = "sync";
    } else {
      img.loading = "lazy";
      img.decoding = "async";
    }
    // 사진마다 잘리는 위치를 다르게 둘 수 있습니다(예: "center 18%").
    if (item.image_focus) img.style.objectPosition = item.image_focus;
    // 사진이 실제로 없으면 깨진 아이콘 대신 사진 영역을 지웁니다(카드 본문은 그대로).
    img.addEventListener("error", function () {
      if (media.parentNode) media.parentNode.removeChild(media);
    });
    media.appendChild(img);
    return media;
  }

  /* ── 뉴스 카드 ─────────────────────────────────────── */
  function newsCard(item) {
    var card = el("article", "card");
    card.id = "news-" + item.id;

    var media = cardMedia(item);
    if (media) card.appendChild(media);

    var body = el("div", "card-body");

    var chiprow = el("div", "chiprow");
    var chip = el("span", "chip");
    var dot = el("i");
    if (item.accent) dot.style.background = item.accent;
    chip.appendChild(dot);
    chip.appendChild(document.createTextNode(item.category || "뉴스"));
    chiprow.appendChild(chip);
    var verified = svg(el("span", "verified"), ICON_CHECK);
    verified.appendChild(document.createTextNode("원문 확인"));
    chiprow.appendChild(verified);
    body.appendChild(chiprow);

    body.appendChild(el("h2", "headline", item.headline || ""));
    if (item.sub) body.appendChild(el("p", "subhead", item.sub));
    // 리드가 부제와 같은 문장이면 한 번만 보여 줍니다(모바일에서 같은 줄이 두 번 반복되지 않게).
    if (item.lead && item.lead !== item.sub) body.appendChild(el("p", "lead", item.lead));

    if (item.points && item.points.length) {
      var ul = el("ul", "points");
      item.points.forEach(function (p) {
        var li = el("li", "point");
        li.appendChild(el("span", "point-label", p.label || ""));
        var right = el("div");
        right.appendChild(multiline("p", "point-title", p.title || ""));
        if (p.text) right.appendChild(el("p", "point-text", p.text));
        li.appendChild(right);
        ul.appendChild(li);
      });
      body.appendChild(ul);
    }

    if (item.tips && item.tips.length) {
      var tips = el("div", "tips");
      tips.appendChild(el("h3", null, "오늘 챙길 것"));
      var tul = el("ul");
      item.tips.forEach(function (t) {
        tul.appendChild(el("li", null, t));
      });
      tips.appendChild(tul);
      body.appendChild(tips);
    }

    if (item.source && item.source.url) {
      var src = el("p", "source");
      src.appendChild(el("span", "media", item.source.media || "출처"));
      if (item.source.published) {
        src.appendChild(el("span", "time", item.source.published));
      }
      var link = document.createElement("a");
      link.href = item.source.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.appendChild(document.createTextNode("원문 보기"));
      svg(link, ICON_OUT);
      src.appendChild(link);
      if (item.source.extra) {
        src.appendChild(el("span", "extra", item.source.extra));
      }
      body.appendChild(src);
    }

    card.appendChild(body);
    return card;
  }

  /* ── 할인 카드 ─────────────────────────────────────── */
  function dealCardId(deal, i) {
    return "deal-" + (deal.id || "idx" + i);
  }

  /* brand_line("롯데백화점 · 겨울 아우터 기획전")에서 상호와 겹치는 앞부분을 덜어냅니다.
     카드에서는 상호와 한 줄로 합쳐 쓰고, 한눈에 보기의 브랜드 이름은 brand_line 앞부분 그대로 씁니다. */
  function brandTail(deal) {
    var parts = String(deal.brand_line || "")
      .split("·")
      .map(function (s) {
        return s.trim();
      })
      .filter(Boolean);
    var store = String(deal.store || "").replace(/\s+/g, "");
    if (parts.length && store && store.indexOf(parts[0].replace(/\s+/g, "")) !== -1) {
      parts = parts.slice(1);
    }
    return parts.join(" · ");
  }

  function dealCard(deal, i) {
    var card = el("article", "card");
    card.id = dealCardId(deal, i);

    // 마감 날짜 칩은 헤드라인 옆이 아니라 사진 오른쪽 위(1시 방향)에 얹습니다.
    // (2026-12-20 사장님 지시: 헤드라인 폭을 날짜 칩이 좁히지 않게)
    var periodBadge = null;
    if (deal.period_short) {
      periodBadge = el("span", "deal-period-badge", deal.period_short);
    }

    var media = cardMedia(deal, "deal-media");
    if (media) {
      if (periodBadge) media.appendChild(periodBadge);
      // 제휴 링크(쿠팡파트너스 등)가 있으면 상품 사진도 같은 링크로 연결합니다.
      var mediaAff = deal.affiliate || {};
      if (mediaAff.url) {
        var mediaLink = document.createElement("a");
        mediaLink.className = "card-media-link";
        mediaLink.href = mediaAff.url;
        mediaLink.target = "_blank";
        mediaLink.rel = "sponsored noopener noreferrer";
        mediaLink.setAttribute(
          "aria-label",
          (deal.title || deal.store || "상품") + (mediaAff.cta_label ? " — " + mediaAff.cta_label : "")
        );
        mediaLink.appendChild(media);
        card.appendChild(mediaLink);
      } else {
        card.appendChild(media);
      }
    }

    var body = el("div", "card-body");

    var head = el("div", "deal-head");
    var left = el("div", "deal-head-left");
    var rate = el("div", "deal-rate");
    // "최대 80%"처럼 붙어야 하는 말은 NBSP로 묶고, 긴 혜택 문구는 좁은 화면에서 줄바꿈되게 합니다.
    rate.appendChild(el("span", "rate-num", keepLinesTogether(deal.benefit || "할인")));
    if (deal.benefit_kind) rate.appendChild(el("small", null, deal.benefit_kind));
    left.appendChild(rate);
    // 상호와 브랜드 줄은 모바일에서 한 줄로 합칩니다(카드를 짧게).
    var storeLine = el("p", "deal-store");
    storeLine.appendChild(document.createTextNode(deal.store || ""));
    var tail = brandTail(deal);
    if (tail) storeLine.appendChild(el("span", "deal-brand", " · " + tail));
    left.appendChild(storeLine);
    head.appendChild(left);
    // 사진이 없는 카드(과거 데이터 포함)나 사진을 불러오지 못한 카드는
    // 예전처럼 헤드라인 옆에 같은 날짜 칩을 둡니다(폴백).
    function putPeriodInHead() {
      if (!deal.period_short || head.querySelector(".period")) return;
      head.appendChild(el("span", "period", deal.period_short));
    }
    if (deal.period_short && !media) putPeriodInHead();
    if (media) {
      var mediaImg = media.querySelector("img");
      if (mediaImg) mediaImg.addEventListener("error", putPeriodInHead);
    }
    body.appendChild(head);

    // 상품 제목도 데이터의 줄바꿈(\n)을 살려 의미 단위에서 두 줄로 나눕니다.
    body.appendChild(multiline("h2", "deal-title", deal.title || ""));

    if (deal.price_now) {
      var price = el("p", "price");
      if (deal.price_before) {
        price.appendChild(el("span", "before", deal.price_before));
        price.appendChild(el("span", "arrow", "→"));
      }
      price.appendChild(el("span", "now", deal.price_now));
      body.appendChild(price);
      // 가격 안내도 데이터의 줄바꿈(\n)을 살려 문장·목록 경계에서 줄을 나눕니다.
      if (deal.price_note) body.appendChild(multiline("p", "price-note", deal.price_note));
    } else if (deal.price_note) {
      body.appendChild(multiline("p", "price-note", deal.price_note));
    }

    if (deal.why) body.appendChild(el("p", "why", deal.why));

    if (deal.conditions && deal.conditions.length) {
      var cond = el("ul", "cond");
      deal.conditions.forEach(function (c) {
        cond.appendChild(el("li", null, c));
      });
      body.appendChild(cond);
    }

    var aff = deal.affiliate || {};
    var href = aff.url || deal.link;
    var isAffiliate = Boolean(aff.url);
    var cta = document.createElement("a");
    cta.className = "cta" + (isAffiliate ? " is-affiliate" : "");
    cta.href = href;
    cta.target = "_blank";
    cta.rel = isAffiliate ? "sponsored noopener noreferrer" : "noopener noreferrer";
    cta.appendChild(
      document.createTextNode(isAffiliate ? aff.cta_label || "할인 혜택 바로가기" : deal.link_label || "할인 혜택 바로가기")
    );
    svg(cta, ICON_OUT);
    body.appendChild(cta);

    // 제휴 링크 필수 문구(예: 쿠팡파트너스)는 잘리지 않는 전용 영역에 그대로 표시합니다.
    if (isAffiliate && aff.disclosure) {
      var disclosure = el("div", "affiliate-disclosure");
      disclosure.setAttribute("role", "note");
      disclosure.appendChild(el("span", "aff-badge", "제휴 안내"));
      disclosure.appendChild(el("p", "aff-text", String(aff.disclosure)));
      body.appendChild(disclosure);
    }

    // 제휴 안내 문구(disclosure)가 이미 있으면 버튼 아래 보조 줄은 붙이지 않습니다(중복 안내 제거).
    if (!(isAffiliate && aff.disclosure)) {
      var note = el("p", "cta-note");
      if (isAffiliate) {
        note.appendChild(document.createTextNode("제휴 링크로 이동합니다 · "));
        note.appendChild(el("span", "ok", aff.provider ? String(aff.provider) : "제휴"));
        note.appendChild(document.createTextNode(" 수수료가 발생할 수 있습니다"));
      } else {
        // 안내 문구는 링크 설명 한 줄만(모바일에서 "공식 페이지"가 두 번 겹치지 않게).
        note.appendChild(document.createTextNode(deal.link_note || "공식 페이지로 이동"));
      }
      body.appendChild(note);
    }

    // 기간이 없는 상품(상시 판매)도 언제 확인한 가격인지 한 줄로 남깁니다.
    if (deal.period || (deal.verified && deal.verified.at)) {
      var src = el("p", "source");
      if (deal.period) {
        src.appendChild(el("span", "media", "행사 기간"));
        src.appendChild(el("span", "time", deal.period));
        if (deal.verified && deal.verified.at) {
          src.appendChild(el("span", "extra", "확인 " + deal.verified.at));
        }
      } else {
        src.appendChild(el("span", "media", "가격 확인"));
        src.appendChild(el("span", "time", deal.verified.at));
      }
      body.appendChild(src);
    }

    card.appendChild(body);
    return card;
  }

  /* ── 할인 한눈에 보기 ───────────────────────────────── */
  function dealBrandName(deal) {
    // brand_line("롯데월드 · 나들이")의 앞부분을 브랜드명으로 씁니다.
    var head = String(deal.brand_line || "").split("·")[0].trim();
    return head || deal.store || "할인";
  }

  /* 한눈에 보기 혜택 문구 — 브랜드/물건 이름 옆에 붙는 한 토막.
     2026-12-18 사장님 지시: 원래가격 → 할인가격(할인율%) 또는 퍼센트만 적고
     날짜(period_short)·행사 설명은 한눈에 보기에 넣지 않습니다.
     (기간·조건은 아래 상세 할인 카드 본문에 그대로 남습니다.) */
  function dealGlanceBenefit(deal) {
    if (deal.glance) return deal.glance;
    var before = deal.price_before;
    var now = deal.price_now;
    var benefit = deal.benefit || "";
    var isPercent = benefit.indexOf("%") >= 0;
    if (before && now) {
      return before + " → " + now + (isPercent ? " (" + benefit + ")" : "");
    }
    if (isPercent) return now ? benefit + " · " + now : benefit;
    return now || benefit;
  }

  function dealGlanceItem(deal, i) {
    // 뉴스 '한눈에 보기'와 같이, 이 페이지 아래의 해당 할인 카드로 스크롤 이동합니다.
    // (공식 할인 페이지는 카드 안의 '할인 혜택 바로가기' 버튼이 엽니다.)
    var targetId = dealCardId(deal, i);
    var li = document.createElement("li");
    var a = document.createElement("a");
    a.href = "#" + targetId;
    a.addEventListener("click", function (ev) {
      ev.preventDefault();
      var target = document.getElementById(targetId);
      if (target) {
        target.scrollIntoView({ behavior: "smooth", block: "start" });
        target.setAttribute("tabindex", "-1");
        target.focus({ preventScroll: true });
      }
      setTab("deals");
    });

    var body = el("span", "g-deal-body");
    var line = el("span", "g-deal-line");
    line.appendChild(el("strong", null, dealBrandName(deal)));
    // 예: "14,900원 → 9,990원 (33%)" — 원래 금액·할인가·할인율만 한 줄로.
    var glanceText = dealGlanceBenefit(deal);
    if (glanceText) line.appendChild(multiline("span", "g-deal-benefit", keepLinesTogether(glanceText)));
    body.appendChild(line);
    a.appendChild(body);

    a.appendChild(svg(el("span", "g-deal-out"), ICON_DOWN));

    a.setAttribute(
      "aria-label",
      [dealBrandName(deal), glanceText.replace(/\s+/g, " ")].filter(Boolean).join(" ") +
        " — 이 페이지의 할인 카드로 이동"
    );

    li.appendChild(a);
    return li;
  }

  /* ── 한눈에 보기 접기/펼치기 ───────────────────────────
     항목이 이 수를 넘으면 위 6개만 보여 주고, 아래 '전체 보기 (총 N건)' 버튼으로
     나머지를 펼칩니다. 펼친 뒤에는 같은 버튼이 '접기'가 됩니다.
     숨긴 항목은 display:none이라 CSS 번호(1~6)도 그대로 이어집니다. */
  var GLANCE_LIMIT = 6;

  function addGlanceToggle(container, listId, total) {
    container.classList.remove("is-collapsed");
    if (total <= GLANCE_LIMIT) return;

    var expanded = false;
    var btn = el("button", "glance-toggle");
    btn.type = "button";
    btn.setAttribute("aria-controls", listId);

    function paint() {
      if (expanded) container.classList.remove("is-collapsed");
      else container.classList.add("is-collapsed");
      btn.setAttribute("aria-expanded", expanded ? "true" : "false");
      btn.textContent = "";
      btn.appendChild(el("span", "glance-toggle-label", expanded ? "접기" : "전체 보기"));
      if (!expanded) btn.appendChild(el("span", "glance-toggle-count", "(총 " + total + "건)"));
      var arrow = el("span", "glance-toggle-arrow");
      svg(arrow, ICON_DOWN);
      btn.appendChild(arrow);
      btn.setAttribute(
        "aria-label",
        expanded ? "한눈에 보기 접기" : "한눈에 보기 전체 보기 — 총 " + total + "건"
      );
    }

    btn.addEventListener("click", function () {
      expanded = !expanded;
      paint();
      // 펼침 상태에서 접을 때 접힌 목록 위로 시야를 되돌립니다.
      if (!expanded) {
        var head = container.getBoundingClientRect();
        if (head.top < 0) container.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    });

    paint();
    container.appendChild(btn);
  }

  /* ── 하루 그리기 ───────────────────────────────────── */
  function renderDay() {
    var day = currentDay();
    var list = $("news-list");
    var dealList = $("deal-list");
    var glance = $("glance");

    $("datechip").textContent = day ? fmtDate(day.date) : "";

    if (!day) {
      renderDateLine($("deal-date"), null);
      renderDateLine($("day-date"), null);
      list.textContent = "";
      list.appendChild(el("p", "error", "브리핑 데이터를 찾지 못했습니다."));
      dealList.textContent = "";
      dealList.appendChild(el("p", "error", "브리핑 데이터를 찾지 못했습니다."));
      return;
    }

    // 두 탭 상단 모두 제목(오늘 검증한 할인 / 오늘 검증한 뉴스) 아래에 날짜·요일을 같은 모양으로 둡니다.
    renderDateLine($("deal-date"), day.date);
    renderDateLine($("day-date"), day.date);
    // 최신 회차 우선 정렬(2026-12-18 18:01 지시): 뉴스 항목에 round(예: '2026-12-19 05:55')가 있으면
    // 늦은 회차가 맨 위로 오게 합니다. 같은 회차끼리는 원래 순서를 지킵니다.
    var dayNews = (day.news || []).slice();
    if (dayNews.some(function (n) { return n.round; })) {
      dayNews.sort(function (a, b) {
        return String(b.round || "").localeCompare(String(a.round || ""));
      });
    }
    var count = dayNews.length;
    var metaBits = [];
    if (day.reference_time) metaBits.push("기준 " + day.reference_time);
    metaBits.push("뉴스 " + count + "건");
    // '오늘의 뉴스' 탭 상단에는 뉴스 건수만 표시합니다(할인 건수는 '검증 할인' 탭 상단에 있음).
    // 2026-12-18 지시: 뉴스 탭에는 할인·DM 문구를 넣지 않음.
    $("day-intro").textContent = day.intro || "";
    $("day-meta").textContent = metaBits.join(" · ");

    // 한눈에 보기
    glance.textContent = "";
    if (count > 1) {
      glance.appendChild(el("h2", null, "한눈에 보기"));
      var ol = el("ol");
      ol.id = "news-glance-list";
      dayNews.forEach(function (n) {
        var li = document.createElement("li");
        var a = document.createElement("a");
        a.href = "#news-" + n.id;
        a.appendChild(document.createTextNode(n.headline || ""));
        a.addEventListener("click", function (ev) {
          ev.preventDefault();
          var target = document.getElementById("news-" + n.id);
          if (target) {
            target.scrollIntoView({ behavior: "smooth", block: "start" });
            target.setAttribute("tabindex", "-1");
            target.focus({ preventScroll: true });
          }
          setTab("news");
        });
        li.appendChild(a);
        ol.appendChild(li);
      });
      glance.appendChild(ol);
      addGlanceToggle(glance, ol.id, count);
      glance.hidden = false;
    } else {
      glance.hidden = true;
    }

    // 뉴스
    list.textContent = "";
    dayNews.forEach(function (n) {
      list.appendChild(newsCard(n));
    });

    // 할인
    dealList.textContent = "";
    var deals = day.deals || [];
    var dmeta = day.deal_meta || {};
    var meta = [];
    if (dmeta.checked_at) meta.push("확인 " + dmeta.checked_at);
    meta.push(deals.length ? "게시 " + deals.length + "건" : "게시 0건");
    $("deal-meta").textContent = meta.join(" · ");
    $("deal-policy").textContent =
      dmeta.policy ||
      "공식 페이지·공식 보도자료에서 기간·혜택·조건을 직접 확인한 건만 게시합니다.";

    // 할인 한눈에 보기 — 항목을 누르면 이 페이지의 그 할인 카드로 이동
    var dealGlance = $("deal-glance");
    dealGlance.textContent = "";
    if (deals.length) {
      dealGlance.appendChild(el("h2", null, "검증 할인 한눈에 보기"));
      var dol = el("ol");
      dol.id = "deal-glance-list";
      deals.forEach(function (d, i) {
        dol.appendChild(dealGlanceItem(d, i));
      });
      dealGlance.appendChild(dol);
      addGlanceToggle(dealGlance, dol.id, deals.length);
      dealGlance.hidden = false;
    } else {
      dealGlance.hidden = true;
    }

    if (deals.length) {
      deals.forEach(function (d, i) {
        dealList.appendChild(dealCard(d, i));
      });
    } else {
      var empty = el("div", "empty");
      empty.appendChild(
        document.createTextNode(
          dmeta.message ||
            "오늘은 기간·조건까지 확인된 공식 할인을 찾지 못했습니다. 확인되지 않은 할인은 올리지 않습니다."
        )
      );
      dealList.appendChild(empty);
    }

    mountAd("ad-feed-1", "in_feed_1");
    mountAd("ad-feed-2", "in_feed_2");
    mountAd("ad-footer", "footer");

    // 아카이브
    var days = (state.data.days || []).filter(function (d) {
      return d.date !== day.date;
    });
    var archive = $("archive");
    var archiveList = $("archive-list");
    archiveList.textContent = "";
    if (days.length) {
      days.slice(0, 14).forEach(function (d) {
        var btn = document.createElement("button");
        btn.type = "button";
        btn.className = "archive-item";
        btn.appendChild(el("strong", null, fmtDate(d.date)));
        btn.appendChild(el("span", null, (d.news || []).length + "건"));
        btn.addEventListener("click", function () {
          state.date = d.date;
          renderDay();
          window.scrollTo({ top: 0, behavior: "smooth" });
        });
        archiveList.appendChild(btn);
      });
      archive.hidden = false;
    } else {
      archive.hidden = true;
    }

    // 최신 날짜일 때만 첫 날짜 표시를 최신으로
    var latest = state.data.days[0];
    if (latest && latest.date === day.date) {
      $("archive-title").textContent = "지난 브리핑";
    }
  }

  /* ── 탭 ─────────────────────────────────────────────── */
  function setTab(tab, opts) {
    state.tab = tab === "news" ? "news" : "deals";
    var isNews = state.tab === "news";
    $("tab-news").setAttribute("aria-selected", isNews ? "true" : "false");
    $("tab-deals").setAttribute("aria-selected", isNews ? "false" : "true");
    $("panel-news").hidden = !isNews;
    $("panel-deals").hidden = isNews;
    // 첫 진입(해시 없음 → 검증 할인)에는 주소를 건드리지 않고,
    // 탭을 눌러 옮길 때만 #news / #deals 로 남깁니다.
    if (history.replaceState && !(opts && opts.keepUrl)) {
      history.replaceState(null, "", isNews ? "#news" : "#deals");
    }
  }

  function bindTabs() {
    $("tab-news").addEventListener("click", function () {
      setTab("news");
    });
    $("tab-deals").addEventListener("click", function () {
      setTab("deals");
    });
    document.querySelector(".tabs").addEventListener("keydown", function (ev) {
      if (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight") return;
      ev.preventDefault();
      setTab(state.tab === "news" ? "deals" : "news");
      $(state.tab === "news" ? "tab-news" : "tab-deals").focus();
    });
  }

  function renderFooter() {
    var site = (state.data && state.data.site) || {};
    $("foot-note").textContent = site.footer_note || "";
    $("foot-affiliate").textContent = site.affiliate_note || "";
  }

  /* ── 오늘·전체(누적) 방문자 수 ────────────────────────
     무료·무가입 카운터 Abacus(abacus.jasoncameron.dev)를 두 키로 씁니다.
     · 'today-brief-YYYY-MM-DD' — 한국 시간(KST) 자정마다 새 키로 초기화되는 오늘 방문자.
     · 'today-brief-total' — 2026-12-18 집계 시작 시점의 오늘 수치에서 이어 쌓는 누적 방문자.
     · 같은 탭 세션에서 새로고침해도 sessionStorage 때문에 각 키가 중복으로 오르지 않습니다.
     · 자동화 브라우저(navigator.webdriver === true)나 미리보기 주소(?preview=1, ?no_count=1)에서는
       /hit로 세지 않고 /get으로 현재 숫자만 읽어 표시합니다(숫자가 1도 오르지 않음).
     · 실패하면 숫자를 지어내지 않고 그 항목만 숨깁니다(하나만 성공하면 그것만 표시). */
  var VISIT_NAMESPACE = "today-brief-t2z44f9pmd";
  var ABACUS_BASE = "https://abacus.jasoncameron.dev/";

  // 자동화(Playwright 등)이거나 미리보기·검증용 주소면 방문자 수를 올리지 않습니다.
  function isNoCountVisit() {
    try {
      if (navigator.webdriver === true) return true;
    } catch (e) {
      /* navigator를 못 읽으면 아래 주소 검사로 이어갑니다 */
    }
    try {
      var search = location.search || "";
      if (typeof URLSearchParams === "function") {
        var q = new URLSearchParams(search);
        return q.get("preview") === "1" || q.get("no_count") === "1";
      }
      return /[?&](preview|no_count)=1(&|$)/.test(search);
    } catch (e) {
      return false;
    }
  }

  function kstDateKey() {
    try {
      return new Intl.DateTimeFormat("en-CA", {
        timeZone: "Asia/Seoul",
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
      }).format(new Date());
    } catch (e) {
      return new Date(Date.now() + 9 * 3600 * 1000).toISOString().slice(0, 10);
    }
  }

  function visitJobs() {
    var dayKey = kstDateKey();
    return [
      { label: "오늘", counter: "today-brief-" + dayKey, store: "tb-visit-" + dayKey },
      { label: "누적", counter: "today-brief-total", store: "tb-visit-total" },
    ];
  }

  // 한 키를 세션당 한 번만 올리고, 화면에 쓸 숫자를 돌려줍니다(실패하면 null).
  // 집계 제외 대상(자동화·미리보기)은 /get으로 읽기만 하고 sessionStorage에도 쓰지 않습니다.
  function countVisit(job) {
    return new Promise(function (resolve) {
      var noCount = isNoCountVisit();
      if (!noCount) {
        try {
          var saved = window.sessionStorage.getItem(job.store);
          if (saved && /^\d+$/.test(saved)) {
            resolve(Number(saved));
            return;
          }
        } catch (e) {
          /* sessionStorage를 못 쓰면 이번 방문에서 한 번 집계합니다 */
        }
      }
      if (typeof fetch !== "function" || typeof AbortController === "undefined") {
        resolve(null);
        return;
      }
      var ctrl = new AbortController();
      var timer = setTimeout(function () {
        ctrl.abort();
      }, 7000);
      fetch(
        ABACUS_BASE +
          (noCount ? "get/" : "hit/") +
          encodeURIComponent(VISIT_NAMESPACE) +
          "/" +
          encodeURIComponent(job.counter),
        { cache: "no-store", signal: ctrl.signal }
      )
        .then(function (res) {
          if (!res.ok) throw new Error("HTTP " + res.status);
          return res.json();
        })
        .then(function (data) {
          clearTimeout(timer);
          var value = data ? Number(data.value) : NaN;
          if (!isFinite(value) || value < 1) throw new Error("invalid count");
          value = Math.floor(value);
          if (!noCount) {
            try {
              window.sessionStorage.setItem(job.store, String(value));
            } catch (e) {
              /* 저장 실패해도 표시는 그대로 */
            }
          }
          resolve(value);
        })
        .catch(function () {
          clearTimeout(timer);
          resolve(null);
        });
    });
  }

  function showVisitors(counts) {
    var node = $("visit-count");
    if (!node) return;
    node.textContent = "";
    var shown = [];
    counts.forEach(function (pair) {
      if (typeof pair.count !== "number" || !isFinite(pair.count) || pair.count < 1) return;
      shown.push(pair);
    });
    if (!shown.length) {
      node.hidden = true;
      return;
    }
    shown.forEach(function (pair, idx) {
      if (idx) node.appendChild(el("span", "visit-sep", "·"));
      var item = el("span", "visit-item");
      item.appendChild(document.createTextNode(pair.label + " "));
      item.appendChild(el("strong", null, Number(pair.count).toLocaleString("ko-KR")));
      item.appendChild(document.createTextNode("명"));
      node.appendChild(item);
    });
    node.setAttribute(
      "aria-label",
      "방문자 수 " + shown.map(function (p) { return p.label + " " + p.count + "명"; }).join(", ")
    );
    node.hidden = false;
  }

  function loadVisitorCount() {
    var node = $("visit-count");
    if (!node) return;
    var jobs = visitJobs();
    Promise.all(jobs.map(countVisit)).then(function (values) {
      showVisitors([
        { label: jobs[0].label, count: values[0] },
        { label: jobs[1].label, count: values[1] },
      ]);
    });
  }

  function fail(message) {
    var p = el("p", "error", message + " ");
    var a = document.createElement("a");
    a.href = "./";
    a.textContent = "다시 불러오기";
    p.appendChild(a);
    // 검증 할인이 기본 화면이라, 어느 탭이 열려 있어도 오류가 보이도록 양쪽에 넣습니다.
    ["news-list", "deal-list"].forEach(function (id) {
      var box = $(id);
      if (!box) return;
      box.textContent = "";
      box.appendChild(p.cloneNode(true));
    });
    $("datechip").textContent = "";
    renderDateLine($("deal-date"), null);
    renderDateLine($("day-date"), null);
  }

  function boot() {
    bindTabs();
    loadVisitorCount();
    // 해시 없이 들어오면 '검증 할인'이 먼저 열립니다. (#news → 뉴스, #deals → 할인)
    if (location.hash === "#news") {
      setTab("news", { keepUrl: true });
    } else {
      setTab("deals", { keepUrl: true });
    }
    // 주소의 해시가 바뀌는 경우(주소창 직접 입력·링크)에도 같은 탭으로 맞춥니다.
    window.addEventListener("hashchange", function () {
      setTab(location.hash === "#news" ? "news" : "deals", { keepUrl: true });
    });

    fetch(DATA_URL, { cache: "no-cache" })
      .then(function (res) {
        if (!res.ok) throw new Error("HTTP " + res.status);
        return res.json();
      })
      .then(function (data) {
        if (!data || !data.days || !data.days.length) {
          fail("아직 올라온 브리핑이 없습니다.");
          return;
        }
        state.data = data;
        state.date = data.days[0].date;
        renderFooter();
        renderDay();
      })
      .catch(function () {
        fail("브리핑을 불러오지 못했습니다. 연결을 확인한 뒤");
      });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
