#!/usr/bin/env bash
# GitHub 저장소로 올리고 GitHub Pages를 켭니다. (처음 한 번만 실행하면 됩니다)
# 사용: ./scripts/deploy_github.sh [저장소이름]   (기본: today-brief)
#
# 준비: 저장소가 미리 있어야 합니다. Pickle의 GitHub 연결은 저장소를 새로 만들 권한이 없어
#       https://github.com/new 에서 공개(Public) 저장소를 만든 뒤 이 스크립트를 실행합니다.
#
# 배포 방식 메모(today-brief에서 확인한 사실):
#   Pickle의 GitHub 연결 토큰은 저장소에 admin 권한이 있어도 Pages 설정 API
#   (POST/PUT/PATCH /repos/{owner}/{repo}/pages)에서는 403 "Resource not accessible by integration"을 받습니다.
#   대신 main을 gh-pages 브랜치로 밀어 넣으면 GitHub이 그 브랜치를 소스로 Pages를 자동으로 켭니다
#   (build_type=legacy, source=gh-pages). 이후 배포는 gh-pages 브랜치 푸시로 이뤄지므로
#   daily_update.sh 도 main과 함께 gh-pages를 밀어 넣습니다.
#   Actions 워크플로(.github/workflows/*.yml)로 우회하는 방법은 토큰에 `workflows` 권한이 없어
#   푸시가 거부됩니다.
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

echo "== 2) 푸시 (main + gh-pages)"
git push -u origin main
git push origin main:gh-pages

echo "== 3) GitHub Pages 상태"
if gh api "repos/$OWNER/$REPO/pages" >/dev/null 2>&1; then
  echo "   이미 켜져 있습니다: $(gh api "repos/$OWNER/$REPO/pages" --jq '.source.branch + " " + .source.path')"
else
  echo "   ! Pages가 아직 켜지지 않았습니다. GitHub 웹에서"
  echo "     Settings > Pages > Source: Deploy from a branch, gh-pages / (root) 로 지정해 주세요."
fi

echo "== 4) 라이브 확인 (최대 3분)"
for i in $(seq 1 18); do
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
