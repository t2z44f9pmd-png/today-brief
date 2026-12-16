#!/usr/bin/env bash
# 오늘의 검증체크 — 매일 아침 자동 게시용.
#   1) 그날 카드뉴스 데이터(projects/insta-cardnews/data/<날짜>-v2.json)로 사이트 데이터를 다시 만들고
#      (뉴스 사진은 카드뉴스 배경 이미지, 할인 사진은 assets/images/library/ 또는 deals JSON의 image 필드)
#   2) 바뀐 게 있으면 커밋해서 GitHub Pages로 푸시합니다.
# 카드뉴스 원본이 아직 없는 날은 아무것도 하지 않고 조용히 끝납니다(빈 날을 억지로 채우지 않음).
# 저장소에는 main(작업 원본)과 gh-pages(실제 배포본) 두 브랜치를 같이 밀어 넣습니다.
# 사용: ./scripts/daily_update.sh [YYYY-MM-DD]
set -euo pipefail

cd "$(dirname "$0")/.."
DATE="${1:-$(TZ=Asia/Seoul date +%Y-%m-%d)}"
CARDNEWS_DIR="${CARDNEWS_DIR:-../../projects/insta-cardnews}"

if [[ ! -f "$CARDNEWS_DIR/data/${DATE}-v2.json" && ! -f "$CARDNEWS_DIR/data/${DATE}.json" ]]; then
  echo "[$DATE] 카드뉴스 원본이 없습니다 ($CARDNEWS_DIR/data/${DATE}-v2.json) — 게시할 새 소식 없음, 종료"
  exit 0
fi

echo "[$(date '+%F %T %Z')] $DATE 브리핑 빌드 시작"
python3 scripts/build_site_data.py --date "$DATE"

if git diff --quiet && git diff --cached --quiet; then
  echo "[$DATE] 바뀐 내용 없음 — 푸시 생략"
  exit 0
fi

git add -A
git commit -m "chore: $DATE 브리핑 업데이트"
git push origin main
git push origin main:gh-pages   # GitHub Pages는 gh-pages 브랜치에서 배포됩니다
echo "[$DATE] 배포 완료 — https://t2z44f9pmd-png.github.io/today-brief/ (반영까지 1~2분)"
