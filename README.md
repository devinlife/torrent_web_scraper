# torrent_web_scraper

등록한 TV 프로그램의 새 회차를 토렌트 게시판에서 찾아 Pi의 Transmission에 자동으로 추가하는 개인용 크롤러다. 사이트가 고장나면 Claude(Doctor)가 원인을 진단한다.

```
Mac (OrbStack)
└─ Docker container  ─  FastAPI + uvicorn (process 1개)
   ├─ Web UI (prod 127.0.0.1:8080, local 127.0.0.1:8180, 각 환경 파일로 포트 변경. preview는 Docker가 배정)
   ├─ Scheduler (asyncio, 주기는 런타임에 변경 가능)
   ├─ Crawler ── Playwright Chromium (--headless=new, ECH) ──→ 토렌트 사이트 3곳
   ├─ Doctor ─── Claude Agent SDK + 전용 진단 도구
   ├─ SQLite (/data/app.db, 호스트 ./data/<env>에 보존)
   └─ Transmission RPC ──→ Pi 192.168.0.10:59090
```

## 왜 이 구조인가

Pi(Raspbian 10, armv7)에서는 최신 도구를 쓸 수 없다. 그래서 크롤링은 Mac의 Docker에서 하고 Pi는 Transmission만 맡는다. 국내 SNI 차단 때문에 curl, requests 같은 일반 HTTP 클라이언트는 TLS 단계에서 끊긴다. ECH를 지원하는 Chromium `--headless=new`만 통과하고, Playwright 기본 headless shell은 ECH가 없어 실패한다.

이미지는 `python:3.12.15-slim-bookworm` 위에 멀티 스테이지로 만든다. 빌드 단계에서 uv로 `.venv`를 만들고, 실행 단계에는 `.venv`와 `app/`만 복사한 뒤 `playwright install --with-deps chromium`으로 전체판 Chromium과 그 시스템 라이브러리만 설치한다(`/ms-playwright`). Firefox, WebKit, uv는 넣지 않는다. 크기는 약 1.5GB이고, 대부분 Chromium(약 590MB)과 Doctor가 쓰는 Claude Code 실행 파일이 든 claude-agent-sdk(약 230MB)다. local과 prod는 같은 Dockerfile을 쓴다. Alpine은 Playwright Chromium이 musl을 지원하지 않아 쓸 수 없다.

## 설치와 실행

- local은 `~/dev-workspace/torrent_web_scraper`에서 `./server.sh local up`으로 시작한다. 기본 설정에는 비밀값이 필요 없다.
- prod는 `~/production/torrent_web_scraper`에 독립적으로 clone한다. 로컬 저장소에서 복제할 때는 `git clone --no-local`을 사용하고 origin을 원격 저장소로 설정한다. 코드, 환경 파일, data를 심볼릭 링크로 공유하지 않는다.
- 운영 폴더에서 `.env.prod`와 기존 `data/prod` 복원을 확인한 뒤 아래 태그 배포 절차를 따른다. 빈 DB는 즉시 크롤링한다. 인증이 없는 웹 UI는 이 Mac에서만 열린다. 실제 주소는 `./server.sh prod url`로 확인한다.

### 설정과 비밀값

각 체크아웃에서 필요한 파일만 만든다. 처음 만들 때는 `(umask 077 && cp -n .env.example .env.local)`을 사용하고 운영 폴더에서는 대상 이름을 `.env.prod`로 바꾼다. 기존 파일은 권한을 600으로 제한한다. 값에 달러 기호나 주석 문자가 있으면 작은따옴표로 감싼다.

| 변수 | 출처 | 필수 여부와 기본값 | 위치와 수명 | 개발 Mac, 작업하는 동안 | 운영 Mac의 독립 체크아웃, 장기 실행 | 개발 Mac의 worktree, 작업 종료까지 |
| 용도 |
|---|---|---|---|
| `RELEASE_TAG`, `RELEASE_SHA` | prod 래퍼 | Git 태그에서 자동 생성 | 배포 버전과 커밋 |
| `APP_ENV` | 환경별 Compose 파일 | 고정, 호스트 직접 실행 시 기본 local | local, preview, prod 중 하나 |
| `DATA_DIR` | Dockerfile | 컨테이너 /data, 호스트 기본 ./data/환경명 | SQLite 저장 경로 |
| `PREVIEW_NAME` | 래퍼 | preview에서 worktree 이름으로 생성 | 화면 표시 |
| `LOCAL_PORT` | .env.local | 선택, 8180 | local 호스트 포트 |
| `PROD_PORT` | .env.prod | 선택, 8080 | prod 호스트 포트 |
| `CLAUDE_CODE_OAUTH_TOKEN`, `ANTHROPIC_API_KEY` | .env.prod | 선택, 기본 비어 있음 | Doctor 사용 시 하나만 채운다. 둘 다 없으면 진단을 차단한다. |
| `TRANSMISSION_URL` | .env.prod | 필수, 기본값 없음 | 계정 정보가 없는 HTTP(S) 기준 주소. /rpc와 /web/을 자동으로 붙인다. 기존 /rpc 주소도 허용한다. |
| `TRANSMISSION_USER`, `TRANSMISSION_PASSWORD` | .env.prod | 필수, 기본값 없음 | Transmission RPC 계정과 암호 |

local과 prod에는 서로 다른 고정 포트(1~65535)를 지정한다. 컨테이너 내부 포트는 모두 8080이다. 래퍼는 기동과 초기화 전에 호스트의 `python3`로 합쳐진 포트 구성을 검사한다. 운영 필수값은 Compose 치환과 앱 시작 시 각각 확인한다. 비밀값이 유출되면 즉시 폐기하고 재발급한다. 실제 설정으로 렌더링한 Compose 출력에는 비밀값이 있으므로 공유하지 않는다.

기존 `.env`는 래퍼가 읽지 않는다. 운영 값은 운영 폴더의 `.env.prod`로 옮기고 기존 `PROD_PORT`는 실제 서비스 포트에 맞춘다. `DEV_PORT`를 변경했다면 `.env.local`의 `LOCAL_PORT`로 옮긴다. 기존 dev 컨테이너를 먼저 중지한다. 기존 로컬 기록이 필요하면 서버를 멈춘 상태에서 `data/dev` 전체를 비어 있는 `data/local`로 복사한다. 설정 변경은 `restart` 대신 `up`으로 반영한다.

### Git 태그로 운영 배포

main에 push하면 GitHub Actions가 테스트 후 Linux ARM64 이미지를 한 번 빌드한다. 운영 자격 증명은 CI에 전달하지 않는다. 개발 체크아웃에서 해당 커밋의 `ci`가 성공한 뒤 새 태그를 만든다. 이미 배포한 태그는 이동하거나 덮어쓰지 않는다.

```sh
# 개발 체크아웃에서 검증한 main 커밋에 태그를 붙인다.
tag=v2.0.0
git tag -a "$tag" -m "$tag" HEAD
git push origin "refs/tags/$tag"
```

태그 push만으로 운영이 바뀌지는 않는다. 운영 Mac에는 Docker Compose, Git, Python 3, GitHub CLI와 Actions 아티팩트 읽기 권한이 필요하다. 작업 중인 크롤링과 진단이 없는지 확인하고 직전 버전과 이미지 ID를 기록한다. 데이터 변경이 있는 배포는 기존 서버를 중지한 뒤 WAL을 포함한 `data/prod`와 설정을 `~/production/backups/torrent_web_scraper-<시각>/`에 백업한다. 백업 폴더는 700, 환경 파일은 600으로 제한한다.

```sh
cd ~/production/torrent_web_scraper
tag=v2.0.0
git fetch origin --tags
git switch --detach "refs/tags/$tag"
./server.sh prod deploy "$tag"   # 승인할 때 prod 입력
./server.sh prod version
```

`deploy`는 태그와 HEAD가 같고 추적 파일 변경이 없을 때만 진행한다. 해당 커밋에서 성공한 main CI의 `scraper-<SHA>` 아티팩트를 가져와 이미지 ID, 아키텍처, 커밋 라벨을 검사한다. Docker Compose는 검증한 `torrent-web-scraper:<SHA>`만 실행한다. 기동 후 `/healthz`의 버전과 커밋, DB 상태, 대시보드 응답을 확인한다.

롤백하려면 직전 태그로 위의 체크아웃과 배포 절차를 반복한다. DB 호환성을 먼저 확인하고 필요하면 전환 후 변경분을 보존한 뒤 호환되는 백업을 복원한다. 두 스케줄러를 동시에 실행하지 않는다. 설치한 이미지 ID는 운영 저장소의 `.git/scraper-images/`에 보관한다. CI 아티팩트는 최대 90일간 보관하므로 롤백할 이미지는 호스트에서 지우지 않는다. 이미지와 아티팩트가 모두 없으면 배포를 중단한다.

## 서버 구동

상시 환경은 local과 prod 두 가지다. preview는 worktree에서 검증할 때만 잠시 띄운다. 각각 별도의 compose 프로젝트, 포트, DB를 쓰므로 동시에 띄워도 서로 영향이 없다. 어느 환경이든 포트는 `127.0.0.1`에만 열린다.

| | local | prod | preview |
|---|---|---|---|
| 위치와 수명 | 개발 Mac, 작업하는 동안 | 운영 Mac의 독립 체크아웃, 장기 실행 | 개발 Mac의 worktree, 작업 종료까지 |
| 용도 | 메인 체크아웃에서 개발 | 실제 다운로드 | 작업(worktree)마다 변경을 실제 URL로 확인 |
| 주소 | http://127.0.0.1:8180 (`LOCAL_PORT`) | http://127.0.0.1:8080 (`PROD_PORT`) | `127.0.0.1`의 빈 포트를 Docker가 배정. `url`로 확인 |
| compose 파일 | `compose.local.yaml` (프로젝트 `torrent_web_scraper-local`) | `compose.prod.yaml` (프로젝트 `torrent_web_scraper-prod`) | `compose.preview.yaml` (프로젝트 `tws-preview-<폴더>-<경로 해시>`) |
| DB | `./data/local/app.db` | `./data/prod/app.db` | 그 worktree의 `./data/preview/app.db` |
| 크롤링 | 모든 실행이 dry-run. Transmission 추가, 다운로드 기록, 사이트 URL 변경, `last_ok_at` 갱신을 하지 않는다 | Transmission에 실제로 추가한다 | local과 같은 dry-run |
| 코드 반영 | `./app`을 마운트하고 `uvicorn --reload`로 저장 즉시 재시작 | 태그로 CI 이미지를 배포 | 이미지에 굽는다. 코드를 바꾸면 `up`으로 재빌드 |
| 재부팅 | 자동으로 뜨지 않는다 | `restart: unless-stopped`이라 OrbStack이 켜지면 자동으로 뜬다 | 자동으로 뜨지 않는다 |
| 화면 표시 | 상단에 `LOCAL` 배지와 dry-run 배너, 탭 제목에 `[local]` | 표시 없음 | 상단에 `PREVIEW <폴더>` 배지와 dry-run 배너, 탭 제목에 `[preview <폴더>]` |

개인용 단일 사용자 서비스라 dev와 staging을 별도로 운영하지 않는다. 외부 쓰기는 테스트 대역으로 확인하고 SQLite 변경은 임시 DB와 preview에서 검증한다. 운영 장애 시 위 백업과 롤백 절차를 따른다. main CI를 통과한 이미지를 태그와 수동 승인으로 prod에 배포한다. 모든 환경에서 같은 Dockerfile, Python, Chromium, SQLite를 사용한다. local의 의존성이나 `uv.lock`을 바꾸면 `./server.sh local up`으로 다시 빌드한다.

### 명령

```sh
./server.sh <local|prod|preview> <command>
```

| 명령 | 동작 |
|---|---|
| `deploy vX.Y.Z` | prod에서 해당 Git 태그의 CI 이미지를 배포한다 |
| `version` | prod에서 실행 중인 태그와 커밋을 표시한다 |
| `up` | local과 preview는 빌드하고 prod는 설치된 이미지로 백그라운드로 띄운다. 상태 검사를 통과하면 URL을 출력한다 |
| `down` | 컨테이너를 내린다. DB는 남는다. preview는 이미지도 지운다 |
| `destroy` | preview 전용. 현재 worktree의 컨테이너, 네트워크, 이미지, `data/preview` 전체를 지운다. 공유 빌드 캐시는 남긴다. |
| `restart` | 컨테이너를 재시작한다(재빌드 없음) |
| `reset` | 내리고 DB를 지운 뒤 다시 띄운다. 시드 데이터로 새로 시작한다. prod는 `prod`를 입력해야 진행한다 |
| `logs` | 로그를 따라 본다 |
| `ps` | 컨테이너 상태를 본다. prod의 healthcheck는 `/healthz`를 1분 간격으로 보고, 응답이 없거나 503이 3번 연달아 나오면 `unhealthy`로 나온다. preview는 `/healthz`와 대시보드(`/`)를 함께 본다 |
| `dry-run` | 크롤링을 한 번 실행하고 로그를 출력한다. Transmission 추가와 URL 변경은 하지 않는다 |
| `url` | 실제 접속 URL 한 줄만 출력한다. 떠 있지 않으면 0이 아닌 종료 코드로 끝난다 |
| `list` | preview 전용. 모든 worktree의 preview를 프로젝트, 상태, URL, 폴더와 함께 보여 준다 |

prod에서 `deploy`, `up`, `down`, `restart`, `reset`, `dry-run`은 확인 문구 `prod`를 입력해야 실행한다. prod의 새 DB에서는 첫 크롤링이 바로 돈다. prod를 `reset`하면 다운로드 기록이 사라지므로 게시판 1~N쪽에 남은 회차를 다시 추가하려 한다(이미 Transmission에 있는 토렌트는 `duplicate`로 기록된다).

### 환경 구분

공통 런타임 설정과 상태 검사는 `compose.base.yaml`에 둔다. `server.sh`가 프로젝트 이름, 환경별 Compose 파일과 설정 파일을 명시한다. 기본 `compose.yaml`은 두지 않는다. `APP_ENV`는 각 Compose 파일이 지정하며 직접 실행할 때 기본값은 `local`이다. `app/config.py`는 알 수 없는 값을 거부하고 prod에서만 실제 다운로드를 허용한다.

래퍼는 셸의 인증 정보와 포트 변수를 제거한 뒤 `--env-file`로 Compose 치환에 사용할 파일을 지정한다. local 설정이 없거나 preview이면 빈 입력을 사용한다. 컨테이너로 파일 전체를 전달하는 `env_file`은 쓰지 않고 `environment`에 명시한 키만 전달한다. 환경 이름은 치환하지 않는다. 일회성 작업은 `dry-run`으로 한정해 추가 인자를 받지 않는다.

local과 preview는 인증 정보 없이 뜬다. Transmission에 쓰거나 유료 진단을 실행할 수 없다. 수동 크롤링은 실제 사이트를 읽고 실행 기록을 해당 환경 DB에 저장한다. `.env*`는 Docker 빌드에서 제외하고 Git에는 빈 `.env.example`만 올린다.

### preview 환경

작업 브랜치마다 git worktree를 만들어 병렬로 개발할 때, 각 작업의 변경을 머지 전에 실제 URL로 확인하는 단명 환경이다. 이름은 Vercel, Netlify 등의 preview environment에서 따왔다.

```sh
# worktree 폴더 안에서
./server.sh preview up            # 빌드하고 웹 UI가 응답하면 URL 출력
URL=$(./server.sh preview url)    # 테스트에서 쓸 URL 한 줄
curl -fsS "$URL/"
./server.sh preview down          # 컨테이너, 네트워크, 이미지를 지운다(./data/preview는 남는다)
./server.sh preview list          # 개발 체크아웃에서 모든 preview 확인
./server.sh preview destroy       # 작업 종료 시 이 preview 데이터까지 삭제
```

- 프로젝트 이름이 worktree 폴더 이름과 경로 해시로 정해지므로 여러 worktree에서 동시에 띄워도 서로를 대체하지 않는다.
- 호스트 포트는 Docker가 배정한다. `.env.local`의 `LOCAL_PORT`는 쓰지 않는다.
- 띄운 쪽이 내린다. 남은 것이 있으면 `list`로 찾아 그 폴더에서 `destroy`한다.

**macOS 로컬 네트워크 권한**: 컨테이너가 LAN의 Pi에 닿으려면 시스템 설정 → 개인정보 보호 및 보안 → 로컬 네트워크에서 OrbStack을 켜고 OrbStack을 재시작해야 한다. 꺼져 있으면 실행 기록에 `transmission FAIL ... timed out`이 남고 상태가 `partial`이 된다. 이때 다운로드는 기록되지 않으므로 다음 실행에서 다시 시도한다.

## 화면

| 화면 | 내용 |
|---|---|
| 대시보드 `/` | 상태 카드(마지막 실행 결과, 다음 실행, 주기 [저장]), [지금 실행](실행 중엔 10초마다 자동 갱신), 통계 타일 4개, 최근 실행과 다운로드 표 |
| 프로그램 `/programs` | 등록(이름 + 해상도 720p/1080p 복수 선택, 안 고르면 무관), 등록 후 해상도 수정(행의 해상도 버튼), 켜기/끄기 스위치, 삭제(확인 후), 마지막 다운로드(회차·사이트·시각, 남은 다운로드 기록이 없으면 `없음`. 기록은 dry-run이 아닌 크롤링이 끝날 때 30일이 지난 것을 지운다). 위에 있을수록 먼저 매칭된다 |
| 사이트 `/sites` | 사이트마다 가로 카드 하나(한 열): URL(새 탭), 켜기/끄기 스위치, 최근 성공(주기의 3배 넘게 없으면 `응답 없음` 경고와 주황 띠), 최근 진단 판정, [진단 · 최대 $1](경고 카드에서만 강조), [수정] 인라인 편집기. 머리 오른쪽에 진단 모델 설정 |
| 실행 상세 `/runs/{id}` | 상태, 시작·소요·매칭·추가, 로그(`FAIL`/`error` 줄 강조) |
| 진단 리포트 `/doctor/{id}` | 판정 카드와 요약, 현재/제안 비교(바뀐 칸 강조)와 [이 설정으로 변경], 근거, 진행 로그(진행 중엔 2초마다 갱신, 끝나면 접힘), 모델과 비용 |

상태는 한국어 배지(원시값은 툴팁)로, 시각은 날짜를 붙여 `10-18 19:23 · 42분 전`처럼(지난해는 `2025-10-18 19:23`) 보인다. 삭제와 사이트 설정 변경은 확인 창을 거친다. 인증 정보를 설정한 prod에서만 진단(최대 $1)을 실행할 수 있다.

스타일은 빌드 없는 CSS 파일 하나(`app/static/app.css`, `/static`으로 제공)다. 다크 모드는 OS 설정을 따른다. 글꼴은 Pretendard를 jsDelivr CDN에서 불러오고, 못 불러오면 시스템 글꼴(Apple SD Gothic Neo 등)로 대체된다. JS는 진단 화면의 htmx와 확인 창뿐이다. 휴대폰 폭(720px 이하)에서는 nav가 둘째 줄로 내려가고 카드와 표가 한 열로 쌓인다.

## 크롤 규칙

- 켜진 사이트의 게시판마다 1~N쪽(`?page=N`)을 본다. N은 사이트 화면에서 사이트별로 정한다(1~10, 기본 3). 2쪽 이후를 못 읽어도 실패로 치지 않는다.
- 제목에 프로그램 이름의 모든 단어가 들어 있고(대소문자 무시) 선택한 해상도 중 하나라도 제목에 있으면 매칭이다. 무관이면 해상도를 보지 않는다. 여러 프로그램이 맞으면 목록 순서상 첫 번째가 이긴다.
- 회차 키는 제목의 `E823.261011` 형식(날짜가 없으면 `E12`)이다.
- 같은 해시나 같은 (프로그램, 회차)는 한 번만 추가한다. 같은 회차가 여러 사이트에 올라와도 하나만 받는다. 회차 키가 없는 글은 해시로만 중복을 막는다.
- 사이트 첫 게시판이 실패하거나 글이 0개면 도메인 번호를 +1..+5까지 바꿔 보고, 글이 나오는 도메인으로 사이트 URL을 갱신한다.
- 같은 사이트(호스트)에 연달아 요청할 때는 2~5초 무작위로 쉬고 요청한다. Doctor 도구 요청도 같다.
- 이미지·폰트·미디어 요청은 막는다(사이트 부하와 크롤링 시간 절감). CSS와 JS는 그대로 받는다.
- 상태: 모두 성공이면 `ok`, 일부 실패면 `partial`, 성공한 사이트가 없으면 `error`.

## 스케줄

local과 preview는 예약 실행을 끈다. 지금 실행 버튼이나 `dry-run`으로만 크롤링한다. 아래는 prod의 동작이다.

- 기본 주기는 60분이고 대시보드에서 분 단위(5..1440)로 바꾸면 바로 반영된다.
- 다음 실행은 마지막 실행 시작 시각 + 주기다. DB에 실행 기록이 없으면 바로 실행하고, 재시작만으로는 추가 실행하지 않는다.
- Mac이 잠자는 동안에는 돌지 않는다. 깨어난 뒤 예정 시각이 지났으면 60초 안에 실행한다.

## Doctor

| 판정 | 의미 |
|---|---|
| `ok` | 정상 |
| `domain_moved` | 도메인 이전 |
| `blocked` | 차단 |
| `site_down` | 사이트 다운 |
| `transient` | 일시 장애 (지금은 접속 안 되지만 최근 크롤링은 성공) |
| `cloudflare` | Cloudflare 사람 인증 필요 |
| `parser_broken` | 사이트는 정상인데 파서가 실패 |

- 도구는 직접 만든 읽기 전용 4개뿐이다: `dns_tls_check`, `browse`, `run_parser`, `probe_domains`. 내장 WebFetch, Bash 등은 막는다(SNI 차단에 걸려 오판하기 때문).
- 모델은 별칭 `sonnet`(기본) 또는 `opus`로 지정해 항상 최신을 쓴다.
- 실행당 최대 15턴, 비용 상한 $1.
- `browse`는 연결 끊김(`ERR_CONNECTION_CLOSED`/`RESET`)이면 5·10·15초 간격으로 다시 시도한다. ECH 설정이 늦게 와서 잠깐 평문 SNI로 붙는 일시 실패를 차단으로 오판하지 않기 위해서다.
- 수정 제안은 자동 반영하지 않는다. 리포트의 [이 설정으로 변경] 버튼을 눌러야 사이트 설정이 바뀐다.
- Chromium은 크롤링과 Doctor가 lock을 공유해서 동시에 하나만 뜬다.

## 데이터

`./data/<env>/app.db`(SQLite, 컨테이너의 `/data`). 테이블은 6개다.

| 테이블 | 내용 |
|---|---|
| `programs` | 등록한 프로그램(이름, 해상도, 켜기) |
| `sites` | 사이트 URL, 게시판 목록, 켜기, 마지막 성공 시각 |
| `settings` | `interval_min`, `doctor_model` |
| `runs` | 실행 기록(상태, 매칭/추가 건수, 로그) |
| `downloads` | 추가한 해시와 회차(중복 방지 기준) |
| `doctor_reports` | 진단 리포트(판정, JSON, 비용, 진행 로그) |

`runs`와 `downloads`는 30일 보존한다. dry-run이 아닌 실행이 끝날 때 `runs`는 시작 시각(`started`), `downloads`는 추가 시각(`added_at`)이 30일 넘게 지난 행을 지운다. 진행 중인 실행과 지금 끝나는 실행은 남긴다. 서버 재시작으로 중단 처리된 실행도 끝난 시각이 아니라 시작 시각으로 센다.

초기 데이터는 테이블이 비어 있을 때만 들어간다.

- 사이트 5곳: 토렌트썸, 토렌트좋다, 토렌트티티(켬), 토렌트알지, 토렌트밤(끔, 예비). 게시판은 사이트마다 예능·오락, 한국드라마, 다큐·교양 3개.
- 프로그램 17개. 놀면 뭐하니와 라디오스타만 켜져 있다.

## 개발

```sh
uv sync --frozen
uv run pytest -q          # 네트워크 없이 fixture로 테스트
./server.sh local up        # 코드 수정은 ./app 저장만으로 반영된다
./server.sh local logs
```

prod에서 `dry-run`을 실행하면 실행 기록이 prod DB에 남으므로 다음 정기 실행 시각이 그만큼 뒤로 밀린다. 크롤링을 확인할 때는 local을 쓴다.

worktree에서 작업한 변경을 실제 URL로 확인할 때는 그 worktree에서 `./server.sh preview up`을 쓴다([preview 환경](#preview-환경)).

이슈를 Archon SDLC 팩으로 트리아지·구현·리뷰해 PR로 만드는 운영 방법은 [docs/archon-factory.md](docs/archon-factory.md)에 있다.

## 범위 밖

사용자 인증과 외부 노출, 알림, 사이트별 전용 파서, Doctor 자동 수정, Pi에서의 실행, Cloudflare 사람 인증 우회.

이 리포의 일부 변경은 agent-pod 워크플로로 만들고 Codex CLI가 교차 리뷰했다.
