#!/bin/bash
# local/prod/preview 서버 제어 래퍼. docker compose 프로젝트를 환경별로 나눠 실행한다.
set -euo pipefail
cd -P "$(dirname "$0")"

usage() {
  cat <<'USAGE'
Usage: ./server.sh <local|prod|preview> <command>

  deploy    (prod) 체크아웃한 태그의 CI 이미지를 배포한다. 예: deploy v2.0.0
  version   (prod) 실행 중인 버전과 커밋을 출력한다.
  up        local과 preview는 빌드하고 prod는 설치된 이미지로 백그라운드로 띄운다. 상태 검사를 통과하면 URL을 출력한다.
  down      컨테이너를 내린다. 데이터(./data/<env>)는 남는다. preview는 이미지도 지운다.
  destroy   (preview) 이 작업의 컨테이너, 네트워크, 이미지와 데이터 폴더를 지운다.
  restart   컨테이너를 재시작한다(이미지 재빌드 없음).
  reset     내리고 DB를 지운 뒤 다시 띄운다. 시드 데이터로 새로 시작한다.
  logs      로그를 따라 본다.
  ps        컨테이너 상태를 본다.
  dry-run   크롤링을 한 번 실행하고 로그를 출력한다. Transmission 추가와 URL 변경은 하지 않는다.
  url       실제 접속 URL 한 줄을 출력한다. 떠 있지 않으면 실패한다.
  list      (preview) 모든 worktree의 preview를 상태, URL, 폴더와 함께 보여 준다.

  local    127.0.0.1:$LOCAL_PORT (기본 8180)   ./data/local      모든 실행이 dry-run, ./app 저장 시 자동 재시작
  prod     127.0.0.1:$PROD_PORT (기본 8080)    ./data/prod     Transmission에 실제로 추가
  preview  127.0.0.1:<Docker가 배정>         ./data/preview  worktree마다 따로 뜨는 dry-run 환경, 빌드 시점 코드로 고정

  local 포트는 .env.local의 LOCAL_PORT로 정한다. prod는 ~/production/torrent_web_scraper의 .env.prod를 쓰며 PROD_PORT로 정한다. preview는 이 값을 쓰지 않는다.
USAGE
}

case "${1-}" in
  local) file=compose.local.yaml ;;
  prod) file=compose.prod.yaml ;;
  preview) file=compose.preview.yaml ;;
  -h | --help) usage; exit 0 ;;
  *) usage >&2; exit 1 ;;
esac
env=$1
prod_root="$HOME/production/torrent_web_scraper"
if [[ $env == prod ]]; then
  if [[ $(pwd -P) != "$prod_root" ]]; then
    echo "prod는 $prod_root 에서만 실행하세요." >&2
    exit 1
  fi
elif [[ $(pwd -P) == "$prod_root" ]]; then
  echo "local과 preview는 개발용 체크아웃에서 실행하세요." >&2
  exit 1
fi
data=data/$env
action=${2-}
if [[ $action == deploy ]]; then
  [[ $env == prod && $# == 3 ]] || { usage >&2; exit 1; }
elif [[ $# != 2 ]]; then
  usage >&2
  exit 1
fi
# Compose는 셸 변수를 --env-file보다 우선한다. 체크아웃 밖의 인증 정보를 상속하지 않는다.
unset TRANSMISSION_URL TRANSMISSION_USER TRANSMISSION_PASSWORD CLAUDE_CODE_OAUTH_TOKEN ANTHROPIC_API_KEY LOCAL_PORT PROD_PORT
env_file=/dev/null
if [[ $env == prod || ( $env == local && -f .env.local ) ]]; then
  env_file=".env.$env"
fi
project="torrent_web_scraper-$env"
up=(up -d --build --wait --wait-timeout 180)
if [[ $env == preview ]]; then
  # worktree마다 다른 compose 프로젝트. 폴더 이름은 읽기용, 경로 해시는 같은 이름의 폴더끼리 겹치지 않게 한다.
  dir=$(basename "$PWD" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9_\n-' '-')
  export PREVIEW_NAME=$dir
  project="tws-preview-$dir-$(printf %s "$PWD" | shasum | cut -c1-6)"
fi
dc() { docker compose --project-directory . --env-file "$env_file" -p "$project" -f compose.base.yaml -f "$file" "$@"; }
# 실제로 열린 포트를 compose에 묻는다(환경별 포트 또는 Docker 자동 배정 반영).
url() {
  local hp
  hp=$(dc port scraper 8080 2>/dev/null) && [[ -n $hp ]] || { echo "$env: 떠 있지 않다." >&2; return 1; }
  echo "http://$hp"
}

if [[ $env == prod ]]; then
  up=(up -d --no-build --pull never --wait --wait-timeout 180)
  RELEASE_TAG=${3:-$(git describe --tags --exact-match --match 'v[0-9]*' HEAD)}
  RELEASE_SHA=$(python3 release.py resolve "$RELEASE_TAG")
  export RELEASE_TAG RELEASE_SHA
  case "$action" in
    deploy|up|down|restart|reset|dry-run)
      if [[ $action == reset ]]; then
        echo "운영 DB와 다운로드 기록이 삭제됩니다. 기존 회차가 다시 추가될 수 있습니다." >&2
      fi
      echo "운영 환경에서 $RELEASE_TAG $action 실행을 승인하려면 prod를 입력하세요." >&2
      if ! read -r answer || [[ $answer != prod ]]; then
        echo "취소했습니다." >&2
        exit 1
      fi
      ;;
  esac
fi

# 삭제 대상이 다른 환경을 가리키는 링크일 수 있다.
if [[ -L data || -L $data ]]; then
  echo "데이터 폴더에 심볼릭 링크를 사용할 수 없습니다." >&2
  exit 1
fi

# 포트 0이나 범위를 지정하면 Docker가 임의 포트를 선택할 수 있다.
if [[ $env != preview && ( $action == deploy || $action == up || $action == reset ) ]]; then
  dc config --format json | python3 -c '
import json, sys
ports = json.load(sys.stdin)["services"]["scraper"]["ports"]
port = str(ports[0].get("published", ""))
if len(ports) != 1 or not port.isdecimal() or not 1 <= int(port) <= 65535:
    sys.exit("고정 포트는 1~65535 사이의 숫자 하나로 지정하세요.")
'
fi

if [[ $env == prod ]]; then
  case "$action" in
    deploy|up|reset|dry-run) python3 release.py "$action" "$RELEASE_TAG" ;;
  esac
fi

case "$action" in
  version)
    [[ $env == prod ]] || { usage >&2; exit 1; }
    curl --noproxy '*' -fsS --max-time 5 "$(url)/healthz" |
      python3 -c 'import json, sys; h=json.load(sys.stdin); print(h["version"], h["revision"])'
    ;;
  deploy|up)
    mkdir -p "$data"
    dc "${up[@]}"
    address=$(url)
    if [[ $env == prod ]]; then
      curl --noproxy '*' -fsS --max-time 5 "$address/healthz" | python3 -c '
import json, os, sys
h = json.load(sys.stdin)
if not (h["ok"] and h["env"] == "prod" and h["db"] == "ok"
        and h["version"] == os.environ["RELEASE_TAG"] and h["revision"] == os.environ["RELEASE_SHA"]):
    sys.exit("배포 버전 또는 상태가 일치하지 않습니다.")
'
      curl --noproxy '*' -fsS --max-time 5 "$address/" >/dev/null
    fi
    echo "$address"
    ;;
  down) if [[ $env == preview ]]; then dc down --rmi local; else dc down; fi ;;
  destroy)
    [[ $env == preview ]] || { usage >&2; exit 1; }
    dc down --rmi local --remove-orphans
    rm -rf -- data/preview
    ;;
  restart) dc restart ;;
  reset)
    dc down
    rm -f "$data"/app.db "$data"/app.db-wal "$data"/app.db-shm
    mkdir -p "$data"
    dc "${up[@]}"
    url
    ;;
  logs) dc logs -f ;;
  ps) dc ps ;;
  dry-run) mkdir -p "$data"; dc run --rm -T scraper python -m app.scheduler --dry-run ;;
  url) url ;;
  list)
    [[ $env == preview ]] || { usage >&2; exit 1; }
    docker ps -a --filter "label=com.docker.compose.service=scraper" \
      --format '{{.Label "com.docker.compose.project"}}\t{{.State}}\t{{.Ports}}\t{{.Label "com.docker.compose.project.working_dir"}}' |
      awk -F'\t' '$1 ~ /^tws-preview-/ { url = "-"; if (match($3, /127\.0\.0\.1:[0-9]+/)) url = "http://" substr($3, RSTART, RLENGTH); print $1, $2, url, $4 }' OFS='\t'
    ;;
  *) usage >&2; exit 1 ;;
esac
