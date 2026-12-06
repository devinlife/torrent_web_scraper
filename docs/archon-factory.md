# Archon SDLC 팩 운영 안내

이 리포의 이슈를 Archon의 번들 `sdlc` 팩이 트리아지하고, 구현해 리뷰한 pull request로 만들고, 사람이 승인하면 머지한다. 이 문서는 무엇이 어디에 설치되었는지, 왜 그렇게 정했는지, 평소에 어떻게 쓰는지를 적는다. 팩의 동작 자체는 [Operate the SDLC factory](https://archon.diy/guides/sdlc-operations/)와 [SDLC factory](https://archon.diy/getting-started/sdlc-factory/)가 설명한다.

## 설치된 것

Archon은 Docker 없이 이 Mac(Mac Studio)에 직접 설치했다. 비밀값은 이 리포에 두지 않는다.

| 항목 | 위치 |
|---|---|
| Archon CLI v0.18.0 | `~/.local/bin/archon` (설치 스크립트가 체크섬을 확인) |
| 프로바이더 플러그인 | `claude`, `codex` (`archon provider add`). Claude Code와 Codex CLI 자체는 fnm 기본 Node의 npm 전역 설치(`~/.local/share/fnm/aliases/default/bin/`)를 쓴다. `codex`는 `#!/usr/bin/env node` 런처라 Archon 프로세스의 `PATH`에 이 폴더가 있어야 한다 |
| forge 플러그인 | `coleam00/Archon/plugins/forge-github@v0.18.0` (`~/.archon/plugins/`) |
| 설치 전역 env | `~/.archon/.env` (권한 600): `CLAUDE_CODE_OAUTH_TOKEN`, `GH_TOKEN`, `HOST=127.0.0.1`, `PORT=3091`, `WEB_UI_ORIGIN=http://localhost:3091`, `ARCHON_TRIGGER_HOST=watson-mac`, `ARCHON_TELEMETRY_DISABLED=1` |
| 설치 전역 설정 | `~/.archon/config.yaml`: 기본 assistant, Claude `settingSources`, 두 CLI 경로, 동시 실행 수, 모델 별칭 |
| 상태와 작업 공간 | `~/.archon/archon.db`(SQLite), `~/.archon/workspaces/devinlife/torrent_web_scraper/`(worktree, 산출물, 로그) |
| 전용 체크아웃 | `~/archon-factory/torrent_web_scraper` (Archon 프로젝트로 등록. 사람이 작업하는 체크아웃과 따로 둔다) |
| 브라우저 도구 | `agent-browser` 0.45.0. fnm 기본 Node에 npm 전역 설치(`~/.local/share/fnm/aliases/default/bin/agent-browser`)라 launchd 작업의 `PATH`에도 보인다. 자체 Chromium 내려받기는 이 네트워크에서 시간 초과라 시스템 Google Chrome으로 돈다(`agent-browser doctor`의 실행 시험 통과). 리뷰의 UX 렌즈와 버그 재현이 쓴다. `playwright-cli`가 설치되면 그쪽이 우선한다 |
| Codex 로그인 | `~/.codex/auth.json`의 ChatGPT 로그인을 그대로 쓴다. Archon에 복사하지 않았다 |

`GH_TOKEN`은 이 리포만 다루는 fine-grained PAT(`devinlife`)다. 권한은 Contents·Pull requests·Issues·Actions 쓰기, Commit statuses·Metadata 읽기. `workflow` 권한이 없으므로 팩은 `.github/workflows/`를 바꾸는 push를 하지 못한다.

리포 쪽 파일:

| 파일 | 내용 |
|---|---|
| `.archon/packs/sdlc.yaml` | 팩 설정(아래 결정 표) |
| `.archon/sdlc/policy/maintainers.json` | `["devinlife"]`. 이 목록의 이슈만 트리아지하고, 이 계정의 리뷰 판정만 머지 게이트가 믿는다 |
| `.archon/sdlc/policy/review-lens.md` | 리뷰 렌즈 규칙. 차단은 결함·계약·불변 조건·거짓 주장에만 한다. drift guard 테스트와 새 테스트 기반 시설은 차단하지 않는다. 고치는 쪽이 이슈보다 크면 차단 대신 discovery. 이미 있던 동작은 discovery |
| `.archon/sdlc/policy/rulings.md` | 메인테이너 판정 모음(#9, #13). 새 의존성은 이슈가 요구할 때만 |
| `.archon/sdlc/policy/build.md` | 팩이 스스로 올린 이슈(본문이 `<!-- archon-discovery`로 시작하거나 split이 만든 것)는 첫 빌드 전에 메인테이너에게 묻는다. 손으로 쓴 이슈는 그대로 빌드한다 |
| `.archon/sdlc/policy/ui-check.md` | 리뷰가 웹 UI를 띄울 때의 이 프로젝트 규칙(임시 `DATA_DIR`, 크롤링 막기, 빈 자격 증명). app·템플릿 변경은 uvicorn, `Dockerfile`·compose·`.dockerignore`·`server.sh` 변경은 worktree별 `./server.sh preview`(첫 빌드 약 21분, 캐시 있으면 약 7초) |
| `.archon/config.yaml` | 새 worktree에서 `uv sync --frozen` |
| `.github/workflows/ci.yml` | pull request와 main push에서 `uv run pytest -q`. 머지 게이트가 이 체크를 본다 |
| `.github/ISSUE_TEMPLATE/work.md` | 작업 계약 이슈 템플릿 |
| `AGENTS.md`, `CLAUDE.md` | 에이전트가 읽는 명령과 불변 조건 |

## 결정

| 결정 | 이유 | 근거 |
|---|---|---|
| 번들 `sdlc` 팩 | 바이너리에 들어 있어 엔진과 버전이 같이 간다. 따로 설치하거나 맞출 것이 없다 | [SDLC factory](https://archon.diy/getting-started/sdlc-factory/) |
| Docker가 아닌 네이티브 설치(v0.18.0 고정) | 배포 문서가 개인 사용에 권하는 방식이고, 팩 설정 안내가 전제하는 방식이다(스케줄은 `archon trigger schedule install`의 launchd 작업). 공식 이미지에는 스케줄러, `uv`, Python이 없고, Codex 토큰을 시작할 때마다 env에서 다시 써서 호스트 로그인과 갱신 토큰이 엇갈린다 | [Deployment](https://archon.diy/deployment/), [Docker](https://archon.diy/deployment/docker/) |
| 자격 증명은 `~/.archon/.env` | Archon은 대상 리포의 `.env` 키를 실행에서 빼 버린다. 사용자 범위 파일이 모든 Archon 프로세스에 읽힌다 | [.env File Locations](https://archon.diy/reference/configuration/#env-file-locations) |
| Codex는 호스트 ChatGPT 로그인 | `ARCHON_CODEX_*` 토큰 복사는 Docker 전용이다. 호스트에서는 `~/.codex` 로그인을 Codex가 직접 읽는다 | [Authenticate Codex](https://archon.diy/getting-started/ai-assistants/#authenticate-codex) |
| Claude `settingSources: [project]` | 개인 `~/.claude`의 플러그인·훅·스킬이 에이전트 run에 섞이지 않게 한다. 리포의 `.claude/`와 `CLAUDE.md`만 읽는다 | [Claude settingSources](https://archon.diy/reference/configuration/#claude-settingsources) |
| 두 CLI 경로를 fnm 기본 별칭으로 고정 | 셸의 fnm 경로(`fnm_multishells/<pid>`)는 셸이 끝나면 사라진다. launchd 작업도 같은 경로를 찾아야 한다 | [Binary path configuration](https://archon.diy/getting-started/ai-assistants/#binary-path-configuration-compiled-binaries-only) |
| 동시 실행: 전체 6, build 3, intake 2 | 한 대의 Mac에서 빌드마다 worktree와 테스트, 리뷰 세션이 돈다. 팩 기본값 10은 이 기계에 많다. 파일럿에서 build 2칸일 때 이슈 하나가 긴 리뷰 루프 둘 뒤에서 85분 기다려 4/2/2에서 올렸다 | [Run limit](https://archon.diy/reference/configuration/#run-limit) |
| 전용 체크아웃을 등록 | 같은 remote의 두 번째 clone은 등록이 거부되고, `worktree.*` 설정은 등록된 체크아웃에서 읽는다. 사람이 쓰는 체크아웃과 섞이지 않게 따로 둔다 | [project add](https://archon.diy/reference/cli/#project-add) |
| `ci: forge` | GitHub Actions의 초록 체크를 머지 게이트가 믿는다. `none`은 에이전트의 검증 보고를 믿는 것이라 CI보다 약하다 | [Choose the pack settings](https://github.com/coleam00/Archon/blob/v0.18.0/.archon/workflows/sdlc/README.md#6-choose-the-pack-settings) |
| `build_lane: auto`, `merge_lane: manual` | 빌드는 알아서 돌고, 머지는 사람이 그 head에서 승인해야 한다. 자동 머지는 운영이 익숙해진 뒤 연다 | 같은 곳 |
| `protected_paths: .archon/**,.github/workflows/**` | 팩 설정·정책과 CI를 바꾸는 PR은 lane과 상관없이 사람이 승인한다 | 같은 곳 |
| `@pr-prepare` = `claude/opus` | sonnet에서는 PR 준비 단계가 이어 갈 PR 번호를 8번 중 2번 빠뜨려 `pr__publish`가 "the caller named pull request N to continue, but prepare declared none"으로 실패했다. 실패한 run은 `archon workflow run archon-build-queue --supersedes <run-id> --detach`로 다시 건다(`--detach` 없이는 포그라운드로 돈다) | 이 리포의 파일럿 |
| 리뷰는 Codex(`@reviewer` = `codex/gpt-6.2-sol`) | 만드는 쪽(Claude)과 다른 모델이 리뷰해야 같은 맹점을 공유하지 않는다. 모델은 팩 관리자들의 벤치 결과(recommended.yaml)를 따랐고 이 계정에서 호출되는 것을 확인했다 | [Policy and models](https://archon.diy/guides/sdlc-operations/#policy-and-models) |
| 웹훅 대신 observe 폴링 | 이 Mac은 공인 주소가 없다. 터널을 열지 않고 Archon이 forge를 주기적으로 읽어 새 이슈, 라벨, 체크 대기를 처리한다 | [Without a webhook](https://archon.diy/guides/workflow-triggers/#without-a-webhook) |

## 이슈로 일 맡기기

이슈를 "작업" 템플릿으로 연다. 본문이 계약이다: Problem, Why it is worth solving, Why now, Desired outcome, Invariants, Acceptance. 빠진 항목이 있으면 빌드 큐가 추측하지 않고 묻는다. 작성자는 `maintainers.json`에 있어야 한다(지금은 `devinlife`만). 다른 사람의 이슈는 `archon-needs-maintainer` 라벨만 받고, 메인테이너가 `archon-triage` 라벨을 붙여야 트리아지된다.

| 단계 | 하는 일 | 남기는 것 |
|---|---|---|
| intake | 작성자 확인, 트리아지 | 경로 라벨 `archon-ready`/`archon-plan`/`archon-investigate`/`archon-split`, 상태 라벨 `archon-needs-contract`/`archon-blocked`/`archon-close`, `archon-type-*`, `archon-size-*` |
| build-queue | 라운드마다 계획·구현·리뷰. Codex가 리뷰한다 | `build/<이슈>-<slug>-<run>` 브랜치, draft PR, 리뷰 코멘트 하나(제자리 수정), 준비되면 ready |
| merge-queue | 리뷰 Ready와 초록 CI를 확인. `merge_lane: manual`이라 머지 전에 묻는다 | 질문(attention), 승인되면 리뷰한 head로 머지 |
| discoveries | run이 작업 밖에서 발견한 것을 이슈로 올리거나 버린다 | 새 이슈 |

라벨은 팩이 처음 쓸 때 만든다. 각 단계의 결과는 `archon state get work/<이슈 번호>`로 본다.

평소에는 아래 "운영 자동화"의 바인딩이 이 단계들을 시작한다. 손으로 돌릴 때는 전용 체크아웃에서 한다. GitHub에 쓰는 명령이다.

```sh
cd ~/archon-factory/torrent_web_scraper
archon workflow run archon-intake --input number=42 --detach
archon workflow wait <run-id> --json
archon workflow run archon-build-queue --input number=42 --item issue-42 --detach
archon workflow run archon-merge-queue --item issue-42 --detach
```

## 질문에 답하기

```sh
archon workflow attention                                              # 기다리는 질문 목록
archon workflow answer --ref ask:<id> --choose merge --text "이유"     # 끝난 run이 이슈에 남긴 질문
archon workflow respond <run-id> <선택> "이유"                          # 멈춘 run의 질문
```

머지 질문의 선택지는 `merge`(그 head로 승인), `return`(텍스트를 고칠 내용으로 빌드 큐에 돌려보냄), `park`(중단) 셋이다. 답의 이유는 이슈 본문의 "Current scope" 절에 날짜와 함께 기록되고, 다음 라운드가 그것을 기준으로 일한다.

## 콘솔

```sh
archon serve        # http://localhost:3091, 127.0.0.1에만 열린다(HOST)
```

3090은 별개의 archon-playground 컨테이너가 쓰므로 `~/.archon/.env`에서 `PORT=3091`, `WEB_UI_ORIGIN=http://localhost:3091`로 옮겼다. 전용 체크아웃에서 위 `PATH`로 `nohup archon serve > ~/.archon/serve.log 2>&1 &`로 띄웠다. launchd 작업이 아니라서 재부팅하면 다시 띄워야 한다(팩 자체는 콘솔 없이 돈다).

처음 실행할 때 서버 실행 파일과 웹 UI를 내려받아 `~/.archon/server/`, `~/.archon/web-dist/`에 둔다.

## 멈추기

```sh
archon hold set     # 새 run을 하나도 시작하지 않는다. 도는 run은 그대로 끝난다
archon hold lift    # 풀고, 그동안 쌓인 시작을 처리한다
archon workflow status --all
archon workflow cancel <run-id>
```

## lane 바꾸기

`.archon/packs/sdlc.yaml`의 `build_lane`, `merge_lane`을 고쳐 PR로 main에 머지한다. run은 원격 기본 브랜치의 파일을 읽으므로 로컬 커밋만으로는 바뀌지 않는다. 이 파일은 `protected_paths`에 들어 있어 사람이 승인해야 머지된다. `build_lane: manual`로 바꾸면 빌드도 시작 전에 묻는다. 자동 머지를 열 때는 `merge_lane: auto`로 바꾸고, `protected_paths`의 경로는 계속 사람이 승인한다.

## 업그레이드

```sh
archon hold set
curl -fsSL https://archon.diy/install | VERSION=<새 버전> INSTALL_DIR="$HOME/.local/bin" bash -s -- --providers claude,codex
archon plugin update coleam00/Archon/plugins/forge-github@<새 버전>
archon doctor && archon validate workflows
archon hold lift
```

프로바이더는 CLI와 버전이 같아야 하므로 설치 스크립트가 다시 추가한다. 띄워 둔 `archon serve`는 재시작한다. wake 작업과 바인딩은 아래 "업그레이드 뒤"를 따른다. 설치된 launchd 작업은 CHANGELOG의 해당 버전 항목을 먼저 읽고, 바뀐 작업은 `remove` 뒤 `install`로 다시 건다.

## 운영 자동화(바인딩·스케줄)

`archon serve` 없이 launchd 작업만으로 돈다. 새 이슈는 1분 안에 intake가 잡는다. 다음 단계는 run이 끝나거나 질문에 답하면 바로 시작되고, 그 사이에 놓친 것은 30분 주기의 pick이 다시 줍는다.

### 바인딩

전용 체크아웃에서 만들었다. 파일은 `~/.archon/bindings/devinlife/torrent_web_scraper/`에 있다. 이 Mac의 경로와 사용자를 담으므로 리포에 넣지 않는다.

```sh
cd ~/archon-factory/torrent_web_scraper
archon pack bindings sdlc --repo github.com/devinlife/torrent_web_scraper --labellers devinlife \
  --only intake,intake-issues,intake-labels,build-queue,build-after-intake,build-after-answer,build-pick,build-pick-after-build,merge-queue,merge-after-build,merge-after-checks,merge-after-answer,build-after-merge-return,merge-pick,discoveries
```

나머지 값은 기본값이다: 호스트 `watson-mac`(`ARCHON_TRIGGER_HOST`), 실행 사용자 `archon trigger whoami`, 실행 위치 전용 체크아웃.

| 종류 | 바인딩 | 등록 |
|---|---|---|
| 이벤트 | `intake-issues`(새 이슈), `intake-labels`(`devinlife`가 붙인 `archon-triage`), `merge-after-checks`(머지 단계가 기다리는 PR 체크 완료) | 각 파일의 JSON 객체를 아래 observe 소스 파일의 `bindings`에 넣는다 |
| run 종료 | `build-after-intake`, `build-pick-after-build`, `merge-after-build`, `build-after-merge-return`. outcome마다 파일 하나, 모두 10개 | `archon trigger add <파일>`. `~/.archon/triggers/`에 복사되고 바로 켜진다 |
| 답변 | `build-after-answer`, `merge-after-answer`(선택지 `merge`·`return`·`park`마다 하나). 모두 4개 | 같다 |
| 타이머 | `build-pick`(30분), `merge-pick`(30분), `discoveries`(4시간) | `archon trigger fire --config <파일>`로 한 번 돌려 확인한 뒤 `archon trigger schedule install --config <파일>` |
| fire 전용 | `intake`, `build-queue`, `merge-queue` | 등록하지 않는다. pick이 파일 경로로 fire한다 |

넣지 않은 것: `split-queue`(큰 이슈 쪼개기. 필요해지면 추가), `discoveries-after-merge`(discoveries는 타이머로만 돈다), `intake-after-merge`(`retriage_merged`를 켜지 않았다), `metrics-*`.

### observe 소스

웹훅 대신 wake 작업이 `~/.archon/sources/github.json`을 읽고 60초마다 `GH_TOKEN`으로 GitHub을 조회한다. 평소에는 시간당 120건 안팎이다.

```json
{
  "version": 1,
  "sources": [{
    "sourceInstanceId": "github-tws",
    "module": "archon:github",
    "observe": { "everySeconds": 60 },
    "config": { "version": 1, "host": "github.com", "bindings": ["<위 이벤트 바인딩 파일 세 개의 객체>"] }
  }]
}
```

`webhookSecretEnv`는 넣지 않았다. 그래서 이 소스는 웹훅 전달을 모두 거부하고 조회만 한다.

폴링은 이력이 아니라 조회 시점의 상태를 본다.

- 보는 것: 새로 열려 열린 채로 있는 이슈, `devinlife`가 붙인 `archon-triage` 라벨, 머지 단계가 기다리는 PR 체크의 완료.
- 못 보는 것: 이슈 수정과 재오픈(바인딩에는 있지만 웹훅으로만 온다), 코멘트, 리뷰 제출. 이슈를 고친 뒤 다시 트리아지하려면 `archon-triage`를 붙인다. 리뷰 스레드 해결, draft 해제, 새 리뷰 판정은 `merge-pick`이 30분마다 다시 읽는다.
- 두 번의 조회 사이에 열렸다 닫힌 이슈, 붙였다 뗀 라벨은 아무것도 시작하지 않는다.
- 설치할 때 이미 있던 이슈(#1)와 라벨도 아무것도 시작하지 않는다. 그 뒤에 열리거나 붙은 것만 시작한다.
- 공개 리포라 누가 이슈를 열어도 intake가 돈다. `maintainers.json`에 없는 작성자의 이슈는 에이전트 없이 `archon-needs-maintainer` 라벨만 받는다.

`ARCHON_WEBHOOK_SOURCES`는 `~/.archon/.env`에 넣지 않았다. 거기 두면 `archon serve`도 같은 소스를 조회한다. wake 작업을 설치하는 셸에서만 설정해, 작업이 `--sources`로 파일을 받게 했다. 조회하는 프로세스는 wake 작업 하나다. 소스 파일을 고치면 wake 작업의 watch가 스스로 끝나고 몇 초 안에 새 파일로 다시 뜬다.

### launchd 작업

`~/Library/LaunchAgents/com.archon.trigger.*.plist` 다섯 개. 모두 `~/.local/bin/archon`을 `ARCHON_HOME=~/.archon`으로 실행한다.

| 라벨(`com.archon.trigger.` 뒤) | 하는 일 | 주기 | 기록 |
|---|---|---|---|
| `workflow-wake-5a49084b…` | `workflow wake --watch --json --sources ~/.archon/sources/github.json`. 답을 받은 run을 이어 가고, 대기 중인 시작을 처리하고, observe 조회와 run 파일 보존 정리를 한다 | 계속 돈다. 5초마다 패스, 조회는 60초마다. 끝나면 5초 안에 다시 뜬다 | `~/.archon/schedules/workflow-wake-5a49084b….last-pass.json`(마지막 패스. 표준 출력은 버린다) |
| `11ec9fe9…` | `build-pick` fire | 1800초 | `~/.archon/schedules/com.archon.trigger.<라벨 뒤 id>.log` |
| `32d64532…` | `merge-pick` fire | 1800초 | 같다 |
| `85d2725d…` | `discoveries` fire | 14400초 | 같다 |
| `isolation-cleanup-5a49084b…` | `isolation cleanup --merged`. 머지된 PR의 worktree를 지운다 | 21600초 | 같다 |

작업은 설치한 셸의 `PATH`를 기록해 그대로 쓴다. 다섯 작업 모두 다음 값으로 설치했다.

```sh
export PATH=/Users/watson/.local/share/fnm/aliases/default/bin:/Users/watson/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
```

launchd 기본 `PATH`(`/usr/bin:/bin:/usr/sbin:/sbin`)에는 `claude`, `codex`가 쓰는 `node`, `uv`, `gh`가 없다. 대화형 셸의 fnm 경로(`fnm_multishells/<pid>`)는 셸과 함께 사라지므로 기록하면 안 된다. 작업을 다시 걸 때도 이 `export`를 먼저 한다.

사용자 LaunchAgent라 이 사용자가 로그인해 있고 Mac이 깨어 있을 때만 돈다. 로그아웃하면 멈추고, 잠자는 동안 놓친 주기는 다시 돌리지 않는다. 로그인하면 wake와 정리 작업은 바로 뜨고, pick과 discoveries는 다음 주기를 기다린다.

### 상태 확인

```sh
archon trigger check                           # 모든 바인딩·타이머의 problems, observing.watcher.lastPass
archon workflow wake schedule status --json    # wake 작업 등록 여부, 마지막 패스의 wake·observe 오류
archon trigger list                            # 최근 receipt. 조회가 시작한 것도 나온다
archon workflow runs                           # 최근 run
archon workflow attention                      # 사람을 기다리는 것
launchctl list | grep com.archon.trigger
archon trigger schedule status --config <바인딩 파일>   # 타이머의 마지막 실행과 로그 경로
```

`problems`가 모두 비어 있고 `lastPass`의 `ok`가 `true`면 정상이다.

### 멈추기와 제거

| 하려는 것 | 명령 |
|---|---|
| 잠시 멈춤 | `archon hold set`. 조회·타이머·run 종료가 만든 시작은 receipt만 남기고 기다린다. `archon hold lift`로 시작된다 |
| 타이머 제거 | `archon trigger schedule remove --config <바인딩 파일>` |
| wake 작업 제거 | `archon workflow wake schedule remove`. 이 작업이나 `archon serve`가 없으면 답한 질문이 이어지지 않고 조회도 멈춘다 |
| 정리 작업 제거 | `archon isolation cleanup schedule remove` |
| run 종료·답변 바인딩 끄기 | `~/.archon/triggers/`에서 그 파일을 지운다. v0.18.0에는 `trigger remove`가 없다 |
| 이벤트 바인딩 끄기 | 소스 파일의 `bindings`에서 뺀다. 파일 자체를 지우면 wake 작업이 소스를 읽지 못해 패스마다 실패한다 |

도는 run은 위 어느 것으로도 멈추지 않는다. `archon workflow status --all`, `archon workflow cancel <run-id>`를 쓴다.

### 업그레이드 뒤

위 "업그레이드" 절의 순서에 이어서 한다.

1. wake 작업은 실행 파일이 바뀐 것을 보고 스스로 끝나며(종료 코드 75) 새 버전으로 다시 뜬다. 다른 작업은 같은 경로를 실행하므로 그대로 둔다. CHANGELOG가 작업을 다시 걸라고 하면 위 `PATH`를 `export`한 셸에서 `remove` 뒤 `install`한다. wake 작업은 `ARCHON_WEBHOOK_SOURCES=/Users/watson/.archon/sources/github.json archon workflow wake schedule install`로 건다.
2. 팩의 바인딩 선언이 바뀌었으면 전용 체크아웃에서 위 `pack bindings` 명령에 `--force`를 붙여 다시 만든다. run 종료·답변 파일은 `archon trigger add`로 다시 넣는다(같은 이름은 덮어쓴다). 새로 생긴 파일은 추가하고, 없어진 파일은 `~/.archon/triggers/`에서 지운다. 이벤트 바인딩 객체는 소스 파일에 다시 옮긴다. 타이머 주기가 바뀌었으면 그 타이머를 `remove` 뒤 `install`한다.
3. `archon trigger check`에 문제가 없는지 본다.

## 운영하며 정한 것

- 수렴하지 않는 리뷰 루프는 계속 돌리지 않고 범위 질문에 빼는 쪽(subtract)으로 답해 끊는다.
- discoveries는 머지 뒤에 이슈를 올리고, 그 이슈는 `archon workflow attention`에서 빌드 여부 답을 기다린다(`build.md`).
- 취소된 run의 draft PR은 열린 채 남는다. 빌드하기로 하면 이어 가고, 이슈를 거절하면 닫는다.
- 실패한 run의 worktree는 살려 둔다. 예약 작업은 머지된 것만 지우므로 `archon isolation cleanup [days]`로 정리한다.
- 정책 파일은 run이 시작할 때 그 run의 체크아웃에서 읽는다. run 도중 머지된 정책은 다음 run부터 적용된다.
