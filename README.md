# 오늘의 검증체크 (Today's Check)

매일 아침, **원문 출처를 확인한 뉴스 3건**과 **기간·조건까지 확인한 공식 할인**만 모아
스마트폰 세로 화면에 맞춰 보여주는 정적 사이트입니다. GitHub Pages로 0원에 돌아갑니다.

- 사이트: https://t2z44f9pmd-png.github.io/today-brief/
- RSS: https://t2z44f9pmd-png.github.io/today-brief/feed.xml
- 만든 방식: 바닐라 HTML/CSS/JS + JSON 데이터. 빌드 도구·프레임워크·외부 CDN 없음.

## 왜 이렇게 만들었나

| 원칙 | 구현 |
| --- | --- |
| 가짜·추측 금지 | 원문 URL이 없는 뉴스는 빌드 단계에서 제외됩니다 (`build_site_data.py`) |
| 할인은 확인한 것만 | `data/deals/<날짜>.json`에 사람이 확인해 적은 것만 게시. 없으면 "확인된 할인 없음"으로 비웁니다 |
| 출처 투명 | 모든 뉴스 카드에 매체·게시 시각·원문 링크 표기 |
| 수익화는 투명하게 | 광고 자리는 꺼져 있고, 쿠팡파트너스 제휴 링크가 들어간 할인 카드에는 필수 제휴 문구를 카드 안 전용 영역에 표시합니다 (아래 설명) |
| 모바일 우선 | 390px 기준으로 설계, 360px까지 넘침 없음 확인 |

## 폴더 구조

```
index.html                 화면 뼈대 (헤더·탭·본문·푸터)
assets/css/style.css       모바일 우선 매거진 UI
assets/js/app.js           data/posts.json을 읽어 카드 렌더링, 탭, 광고 자리
data/posts.json            사이트가 실제로 읽는 데이터 (뉴스+할인+설정)
data/deals/<날짜>.json      그날 검증한 할인 원본 (사람이 작성)
data/overrides/<날짜>.json  카드뉴스 문장을 웹용 문장으로 다듬은 것 (선택)
images/<날짜>/*.jpg        카드 사진 (1000px JPEG로 자동 축소)
assets/images/library/*.jpg 할인 카드용 공용 사진 보관함 (로고·인물 얼굴 없는 AI 생성 배경)
images/og.jpg              공유 미리보기 이미지
scripts/build_site_data.py 카드뉴스 데이터 + 할인 JSON → posts.json + feed.xml + sitemap.xml
scripts/daily_update.sh    매일 06:30 자동 게시용 원커맨드
tools/screenshot.py        로컬 미리보기 + 모바일/데스크톱 캡처 + 넘침 점검
tools/verify_deals_first.py 기본 탭·탭 순서·해시·깨짐·넘침·콘솔 오류 자동 점검
feed.xml, sitemap.xml, robots.txt, favicon.svg
```

## 첫 화면

- 탭 순서는 **검증 할인(왼쪽) | 오늘의 뉴스(오른쪽)** 이고, 해시 없이 접속하면 **검증 할인**이 먼저 열립니다(2026-12-17 사장님 지시).
- `#news` / `#deals` 해시로 직접 들어오면 그 탭이 열립니다. 주소는 첫 진입 때 건드리지 않고, 탭을 옮길 때만 해시가 붙습니다.
- `build_site_data.py` · `daily_update.sh`는 index.html을 다시 쓰지 않으므로 매일 자동 업데이트해도 이 순서가 유지됩니다.

## 카드 사진(썸네일)

모든 뉴스·할인 카드 위에 16:10(데스크톱 16:9, 할인은 더 낮게) 비율의 대표 사진이 붙습니다.
사진이 없으면 사진 영역 자체를 그리지 않아 카드가 깨지지 않습니다(빌드 때 경고만 남김).

- **뉴스**: 카드뉴스 배경 이미지(`insta-cardnews/assets/<날짜>-v2-bright/set1-cover.png`)를
  1000px JPEG로 줄여 `images/<날짜>/`에 넣습니다. 날짜 폴더 이름이 `-v2-` 없는 형태여도 찾습니다.
  다른 사진을 쓰고 싶으면 `data/overrides/<날짜>.json`의 `news.<id>.image_source`에 파일 이름을 적습니다.
- **할인**: 아래 순서로 고릅니다 (`build_site_data.py`의 `deal_image()`).
  1. `data/deals/<날짜>.json`의 `image` — 사이트 기준 경로(예: `assets/images/library/burger.jpg`)
  2. `image_source` — 보관함 파일 이름(그대로 연결) 또는 워크스페이스 경로(사이트로 복사)
  3. 상호·제목 글자로 보관함 사진 자동 선택 (커피·케이크·버거·놀이공원·화장품·아웃도어 등)
  4. 없으면 사진 없이 게시
- 사진 잘리는 위치는 기본 가운데입니다. JSON에 `"image_focus": "center 16%"`처럼 적으면 그 사진만 위·아래를 더 보여줍니다.
- 사진은 **로고·글자·실존 인물 얼굴이 없는 AI 생성 배경**만 씁니다. 기사·쇼핑몰 원본 사진은 쓰지 않습니다.
  새 사진이 필요하면 `images`로 만들고 `assets/images/library/`에 넣으면 다음 날부터 후보가 됩니다.

## 매일 아침 갱신하는 방법

```bash
# 1) 그날 뉴스 카드뉴스 데이터가 있어야 합니다
#    projects/insta-cardnews/data/2026-12-16-v2.json
# 2) 할인을 직접 확인해 적습니다 (선택, 없으면 할인 탭은 비워 둡니다)
#    data/deals/2026-12-16.json
# 3) 빌드 + 커밋 + 푸시
./scripts/daily_update.sh 2026-12-16
```

`daily_update.sh`는 날짜를 생략하면 오늘(KST)로 돌고, 바뀐 게 없으면 푸시하지 않습니다.
06:30 자동 실행은 Pickle 예약 작업에서 이 스크립트를 부르면 됩니다.

## 수익화 붙이는 곳

`data/posts.json`의 `site.monetization`만 고치면 코드는 건드릴 필요가 없습니다.

```json
"adsense": {
  "enabled": true,
  "client": "ca-pub-0000000000000000",
  "slots": { "in_feed_1": "1234567890", "in_feed_2": "1234567890", "footer": "1234567890" }
}
```

- `enabled`가 `false`이거나 슬롯 ID가 비어 있으면 **광고 자리 자체를 만들지 않습니다** (빈 박스가 보이지 않음).
- 제휴 링크(쿠팡파트너스·토스 쉐어링크)는 그날 할인 JSON의 `affiliate.url`만 채우면 됩니다.
  버튼이 그 링크로 바뀌고, 문구가 "제휴 링크로 이동합니다 · ○○ 수수료가 발생할 수 있습니다"로
  자동 교체되며 `rel="sponsored"`가 붙습니다. 어느 링크가 제휴인지 숨기지 않습니다.
- `affiliate.disclosure`에 필수 제휴 문구를 적으면 CTA 버튼 바로 아래 `제휴 안내` 전용 영역
  (`.affiliate-disclosure`)에 줄바꿈되어 그대로 표시됩니다. 쿠팡파트너스 필수 문구는
  `이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.` 입니다.
  제휴 링크가 처음 들어가면 `data/posts.json`의 `site.affiliate_note`와 `deal_meta.policy`도
  제휴 링크가 있음을 알리도록 함께 고칩니다.

## 확인한 것

- 모바일 390×844, 360×780, 데스크톱 1280×900에서 가로 넘침 없음, 이미지 깨짐 없음, 콘솔 오류 없음
- 라이브 URL HTTP 200, GitHub Pages 배포 완료

## 라이선스

이 저장소의 글·이미지 구성은 자유롭게 참고해도 되지만, 뉴스 원문의 저작권은 각 매체에 있습니다.
