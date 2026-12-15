#!/usr/bin/env bash
# GitHub 저장소로 올리고 GitHub Pages를 켭니다. (처음 한 번만 실행하면 됩니다)
# 사용: ./scripts/deploy_github.sh [저장소이름]   (기본: today-brief)
#
# 준비: 저장소가 미리 있어야 합니다. Pickle의 GitHub 연결은 저장소를 새로 만들 권한이 없어
#       https://github.com/new 에서 공개(Public) 저장소를 만든 뒤 이 스크립트를 실행합니다.
set -euo pipefail

cd "$(dirname "$0")/.."
OWNER="t2z44f9pmd-png"
REPO="${1:-today-brief}"
REMOTE="https://github.com/$OWNER/$REPO.git"
SITE="https://$OWNER.github.io/$REPO/"

echo "== 1) 원격 연결: $REMOTE"
if git remote get-url origin >/dev/null 2>&1; then
  git remote set-url origin "$REMOTE"
else
  git remote add origin "$REMOTE"
fi

echo "== 2) 푸시"
git push -u origin main

echo "== 3) GitHub Pages 켜기"
if gh api "repos/$OWNER/$REPO/pages" >/dev/null 2>&1; then
  echo "   이미 켜져 있습니다."
else
  if gh api -X POST "repos/$OWNER/$REPO/pages" \
      -f "source[branch]=main" -f "source[path]=/" >/dev/null 2>&1; then
    echo "   Pages 활성화 요청 완료."
  else
    echo "   ! Pages를 켜지 못했습니다. GitHub 웹에서 Settings > Pages > Source: Deploy from a branch, main / (root) 로 지정해 주세요."
  fi
fi

echo "== 4) 라이브 확인 (최대 5분)"
for i in $(seq 1 30); do
  code=$(curl -s -o /dev/null -w "%{http_code}" -L --max-time 20 "$SITE" || echo "000")
  echo "   [$i] HTTP $code  $SITE"
  if [ "$code" = "200" ]; then
    echo "== 완료: $SITE"
    exit 0
  fi
  sleep 10
done

echo "== 빌드가 아직 진행 중일 수 있습니다. 1~2분 뒤 $SITE 를 다시 확인하세요."
exit 1
