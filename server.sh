#!/bin/bash
# dev/prod/preview 서버 제어 래퍼. docker compose 프로젝트를 환경별로 나눠 실행한다.
set -euo pipefail
cd "$(dirname "$0")"

usage() {
  cat <<'USAGE'
Usage: ./server.sh <dev|prod|preview> <command>

  up        이미지를 빌드하고 백그라운드로 띄운다. preview는 웹 UI가 응답할 때까지 기다린 뒤 URL을 출력한다.
  down      컨테이너를 내린다. 데이터(./data/<env>)는 남는다. preview는 이미지도 지운다.
  restart   컨테이너를 재시작한다(이미지 재빌드 없음).
  reset     내리고 DB를 지운 뒤 다시 띄운다. 시드 데이터로 새로 시작한다.
  logs      로그를 따라 본다.
  ps        컨테이너 상태를 본다.
  dry-run   크롤링을 한 번 실행하고 로그를 출력한다. Transmission 추가와 URL 변경은 하지 않는다.
  url       실제 접속 URL 한 줄을 출력한다. 떠 있지 않으면 실패한다.
  list      (preview) 모든 worktree의 preview를 상태, URL, 폴더와 함께 보여 준다.

  dev      127.0.0.1:$DEV_PORT (기본 8081)   ./data/dev      모든 실행이 dry-run, ./app 저장 시 자동 재시작
  prod     127.0.0.1:$PROD_PORT (기본 8080)  ./data/prod     Transmission에 실제로 추가
  preview  127.0.0.1:<Docker가 배정>         ./data/preview  worktree마다 따로 뜨는 dry-run 환경, 빌드 시점 코드로 고정

  dev, prod 포트는 .env의 DEV_PORT, PROD_PORT로 정한다. preview는 이 값을 쓰지 않는다.
USAGE
}

case "${1-}" in
  dev) file=compose.dev.yaml ;;
  prod) file=compose.yaml ;;
  preview) file=compose.preview.yaml ;;
  -h | --help) usage; exit 0 ;;
  *) usage >&2; exit 1 ;;
esac
env=$1
data=data/$env
project=() up=(up -d --build)
if [[ $env == preview ]]; then
  # worktree마다 다른 compose 프로젝트. 폴더 이름은 읽기용, 경로 해시는 같은 이름의 폴더끼리 겹치지 않게 한다.
  dir=$(basename "$PWD" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9_\n-' '-')
  export PREVIEW_NAME=$dir
  project=(-p "tws-preview-$dir-$(printf %s "$PWD" | shasum | cut -c1-6)")
  up+=(--wait --wait-timeout 180)
fi
dc() { docker compose -f "$file" ${project[@]+"${project[@]}"} "$@"; }  # bash 3.2: an empty array trips set -u
# 실제로 열린 포트를 compose에 묻는다(.env의 *_PORT 또는 Docker 자동 배정 반영).
url() {
  local hp
  hp=$(dc port scraper 8080 2>/dev/null) && [[ -n $hp ]] || { echo "$env: 떠 있지 않다." >&2; return 1; }
  echo "http://$hp"
}
# preview의 healthcheck는 /healthz만 본다. URL을 주기 전에 대시보드(/)도 응답하는지 확인한다(최대 약 20초).
ready_url() {
  local u
  u=$(url)
  if [[ $env == preview ]] && ! curl -fsS --noproxy '*' --retry 10 --retry-delay 2 --retry-all-errors -o /dev/null "$u/"; then
    echo "$env: 웹 UI(/)가 응답하지 않는다. ./server.sh preview logs로 확인한다." >&2
    return 1
  fi
  echo "$u"
}

case "${2-}" in
  up)
    mkdir -p "$data"
    dc "${up[@]}"
    u=$(ready_url)
    echo "$env: $u"
    ;;
  down) if [[ $env == preview ]]; then dc down --rmi local; else dc down; fi ;;
  restart) dc restart ;;
  reset)
    if [[ $env == prod ]]; then
      # 다운로드 기록이 사라지면 첫 페이지에 남은 회차를 다시 추가하려 한다.
      read -r -p "prod DB($data/app.db)와 다운로드 기록을 지웁니다. 계속하려면 prod를 입력: " answer
      [[ $answer == prod ]] || { echo "취소했다." >&2; exit 1; }
    fi
    dc down
    rm -f "$data"/app.db "$data"/app.db-wal "$data"/app.db-shm
    mkdir -p "$data"
    dc "${up[@]}"
    u=$(ready_url)
    echo "$env: $u (DB 초기화)"
    ;;
  logs) dc logs -f ;;
  ps) dc ps ;;
  dry-run) mkdir -p "$data"; dc run --rm scraper python -m app.scheduler --dry-run ;;
  url) url ;;
  list)
    [[ $env == preview ]] || { usage >&2; exit 1; }
    docker ps -a --filter "label=com.docker.compose.service=scraper" \
      --format '{{.Label "com.docker.compose.project"}}\t{{.State}}\t{{.Ports}}\t{{.Label "com.docker.compose.project.working_dir"}}' |
      awk -F'\t' '$1 ~ /^tws-preview-/ { url = "-"; if (match($3, /127\.0\.0\.1:[0-9]+/)) url = "http://" substr($3, RSTART, RLENGTH); print $1, $2, url, $4 }' OFS='\t'
    ;;
  *) usage >&2; exit 1 ;;
esac
