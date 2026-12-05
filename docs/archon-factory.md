# Archon SDLC 팩 운영 안내

이 리포의 이슈를 Archon의 번들 `sdlc` 팩이 트리아지하고, 구현해 리뷰한 pull request로 만들고, 사람이 승인하면 머지한다. 이 문서는 무엇이 어디에 설치되었는지, 왜 그렇게 정했는지, 평소에 어떻게 쓰는지를 적는다. 팩의 동작 자체는 [Operate the SDLC factory](https://archon.diy/guides/sdlc-operations/)와 [SDLC factory](https://archon.diy/getting-started/sdlc-factory/)가 설명한다.

## 설치된 것

Archon은 Docker 없이 이 Mac(Mac Studio)에 직접 설치했다. 비밀값은 이 리포에 두지 않는다.

| 항목 | 위치 |
|---|---|
| Archon CLI v0.18.0 | `~/.local/bin/archon` (설치 스크립트가 체크섬을 확인) |
| 프로바이더 플러그인 | `claude`, `codex` (`archon provider add`). Claude Code와 Codex CLI 자체는 fnm 기본 Node의 npm 전역 설치(`~/.local/share/fnm/aliases/default/bin/`)를 쓴다. `codex`는 `#!/usr/bin/env node` 런처라 Archon 프로세스의 `PATH`에 이 폴더가 있어야 한다 |
| forge 플러그인 | `coleam00/Archon/plugins/forge-github@v0.18.0` (`~/.archon/plugins/`) |
| 설치 전역 env | `~/.archon/.env` (권한 600): `CLAUDE_CODE_OAUTH_TOKEN`, `GH_TOKEN`, `HOST=127.0.0.1`, `WEB_UI_ORIGIN`, `ARCHON_TRIGGER_HOST=watson-mac`, `ARCHON_TELEMETRY_DISABLED=1` |
| 설치 전역 설정 | `~/.archon/config.yaml`: 기본 assistant, Claude `settingSources`, 두 CLI 경로, 동시 실행 수, 모델 별칭 |
| 상태와 작업 공간 | `~/.archon/archon.db`(SQLite), `~/.archon/workspaces/devinlife/torrent_web_scraper/`(worktree, 산출물, 로그) |
| 전용 체크아웃 | `~/archon-factory/torrent_web_scraper` (Archon 프로젝트로 등록. 사람이 작업하는 체크아웃과 따로 둔다) |
| Codex 로그인 | `~/.codex/auth.json`의 ChatGPT 로그인을 그대로 쓴다. Archon에 복사하지 않았다 |

`GH_TOKEN`은 이 리포만 다루는 fine-grained PAT(`devinlife`)다. 권한은 Contents·Pull requests·Issues·Actions 쓰기, Commit statuses·Metadata 읽기. `workflow` 권한이 없으므로 팩은 `.github/workflows/`를 바꾸는 push를 하지 못한다.

리포 쪽 파일:

| 파일 | 내용 |
|---|---|
| `.archon/packs/sdlc.yaml` | 팩 설정(아래 결정 표) |
| `.archon/sdlc/policy/maintainers.json` | `["devinlife"]`. 이 목록의 이슈만 트리아지하고, 이 계정의 리뷰 판정만 머지 게이트가 믿는다 |
| `.archon/sdlc/policy/ui-check.md` | 리뷰가 웹 UI를 띄울 때의 이 프로젝트 규칙(임시 `DATA_DIR`, 크롤링 막기, 빈 자격 증명) |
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
| 동시 실행: 전체 4, build 2, intake 2 | 한 대의 Mac에서 빌드마다 worktree와 테스트, 리뷰 세션이 돈다. 팩 기본값 10은 이 기계에 많다 | [Run limit](https://archon.diy/reference/configuration/#run-limit) |
| 전용 체크아웃을 등록 | 같은 remote의 두 번째 clone은 등록이 거부되고, `worktree.*` 설정은 등록된 체크아웃에서 읽는다. 사람이 쓰는 체크아웃과 섞이지 않게 따로 둔다 | [project add](https://archon.diy/reference/cli/#project-add) |
| `ci: forge` | GitHub Actions의 초록 체크를 머지 게이트가 믿는다. `none`은 에이전트의 검증 보고를 믿는 것이라 CI보다 약하다 | [Choose the pack settings](https://github.com/coleam00/Archon/blob/v0.18.0/.archon/workflows/sdlc/README.md#6-choose-the-pack-settings) |
| `build_lane: auto`, `merge_lane: manual` | 빌드는 알아서 돌고, 머지는 사람이 그 head에서 승인해야 한다. 자동 머지는 운영이 익숙해진 뒤 연다 | 같은 곳 |
| `protected_paths: .archon/**,.github/workflows/**` | 팩 설정·정책과 CI를 바꾸는 PR은 lane과 상관없이 사람이 승인한다 | 같은 곳 |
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

바인딩을 설치하기 전에는 전용 체크아웃에서 손으로 돌린다. GitHub에 쓰는 명령이다.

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
archon serve        # http://localhost:3090, 127.0.0.1에만 열린다(HOST)
```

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

프로바이더는 CLI와 버전이 같아야 하므로 설치 스크립트가 다시 추가한다. 띄워 둔 `archon serve`와 `workflow wake --watch`는 재시작한다. 설치된 launchd 작업은 CHANGELOG의 해당 버전 항목을 먼저 읽고, 바뀐 작업은 `remove` 뒤 `install`로 다시 건다.

## 운영 자동화(바인딩·스케줄)

2단계에서 채운다: 설치할 바인딩 목록, observe 소스 파일, wake 타이머, merged worktree 정리 스케줄, launchd 작업의 `PATH`.
