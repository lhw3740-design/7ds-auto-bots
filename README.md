# 7ds-auto-bots

일곱 개의 대죄 GRAND CROSS 마수전 자동 전투 봇 모음 (BlueStacks + ADB + 이미지 인식, C#·Python).

- `ratatoskr/` — 라타토스크 1~3층 루프 봇
- `surt/` — 수르트 & 태초의 불꽃 1층 반복 봇
- `skoll-hati/` — 초월의 스콜과 하티 4층 봇
- `hraesvelgr/` — 초월의 흐레스벨그 4층 봇
- `eikthyrnir/` — 초월의 에이크쉬르니르 4층 봇
- `eikthyrnir/farm/` — 에이크 1~3층 AUTO 수급·강물의 근원 부족 시 자동 전환
- `pybattle/` — 초월 마수전 Python 봇 공통 코드
- `docs/bosses.md` — 보스별 기믹·공략 정리
- 작업 규칙과 로드맵: `CLAUDE.md`

## 초월 4층 성공률 집계

`python3 tools/boss_results.py`로 보스별 누적 승/시도, 성공률, 패배·포기·정지 횟수와 최근 3회 결과를 확인한다(게임 조작 없음).
여러 작업공간의 기록을 합치려면 `python3 tools/boss_results.py ../claude .`처럼 저장소 루트를 나열한다.
같은 시각·결과의 복사 기록은 중복 제외한다. `--recent 10`으로 최근 표본 수를 바꿀 수 있다.
성공률의 분모에는 포기·정지도 포함하며, 결과가 기록되지 않은 입장 실패는 제외한다. 개발 중 여러 버전의 누적 수치와 최신 테스트 수치는 구분해서 본다.

## 스콜과 하티 바로 실행하기

아래는 **메인 실행 저장소** `/Users/hyeonwoo/orca/7ds-auto-bots` 기준이다. `workspaces/.../codex` 등 개발 작업공간과 로그가 따로 저장되므로 실행 경로를 확인한다.

최초 한 번 Python 환경을 준비한다. 메인 저장소에 `.venv`가 없으면 먼저 이 명령을 실행한다.

```sh
cd "/Users/hyeonwoo/orca/7ds-auto-bots"
python3 -m venv .venv
.venv/bin/python -m pip install numpy Pillow
```

그다음 게임에서 **스콜과 하티 4층 목록 또는 입장 화면**과 등록된 전용 팀을 준비하고, 아래를 실행한다. 한 코드 블록 안의 명령을 위에서부터 실행하면 된다.

```sh
cd "/Users/hyeonwoo/orca/7ds-auto-bots"
.venv/bin/python -u skoll-hati/bot.py run 20
```

`skoll-hati` 폴더로 들어갈 필요가 없다. `.venv/bin/python`을 직접 지정하므로 새 터미널에서도 가상환경 활성화 명령이 필요 없다. `20`을 `1`, `3`, `5` 등으로 바꾸면 최대 도전 횟수가 바뀐다.

다른 터미널에서 진행 확인 / 정지:

```sh
# 진행 확인. 여기서 Ctrl+C를 누르면 로그 보기만 종료한다.
tail -f "/Users/hyeonwoo/orca/7ds-auto-bots/skoll-hati/log.txt"
```

```sh
# 봇 정지 요청. 로그에서 종료된 것을 확인한 뒤 다른 봇을 실행한다.
touch "/Users/hyeonwoo/orca/7ds-auto-bots/skoll-hati/stop"
```

현재 위치와 무관하게 실행하려면 Python과 파일을 모두 절대경로로 지정한다(위의 최초 환경 준비 후).

```sh
"/Users/hyeonwoo/orca/7ds-auto-bots/.venv/bin/python" -u "/Users/hyeonwoo/orca/7ds-auto-bots/skoll-hati/bot.py" run 20
```

## 폴더로 바로 가기 / 경로 오류 해결

`skoll-hati`는 실행 파일이 아닌 **폴더**이고, 안의 `bot.py`가 Python 실행 파일이다. 터미널에서 `skoll-hati`나 `skoll-hati/bot.py`만 입력하지 말고, 이동에는 `cd`, 실행에는 위의 Python 명령을 사용한다. 폴더 이름에는 일반 하이픈 `-`가 하나 들어간다.

```sh
pwd                                                       # 현재 터미널 위치
ls "/Users/hyeonwoo/orca/7ds-auto-bots/skoll-hati"           # bot.py 등 내용 확인
cd "/Users/hyeonwoo/orca/7ds-auto-bots/skoll-hati"           # 스콜·하티 폴더로 이동
open "/Users/hyeonwoo/orca/7ds-auto-bots/skoll-hati"         # Finder에서 폴더 열기
```

| 증상 | 확인·해결 |
|---|---|
| `cd: no such file or directory: skoll-hati` | 현재 위치가 저장소 루트가 아닐 수 있다. 위의 절대경로 `cd` 또는 폴더 이동 없는 실행 명령 사용 |
| `permission denied: skoll-hati` / `is a directory` | 폴더를 명령으로 실행한 경우. `cd`로 이동하거나 Python으로 `bot.py` 실행 |
| `can't open file .../bot.py` | 파일 상대경로와 현재 위치 확인. 위의 절대경로 실행 명령 사용 |
| `.venv/bin/python: no such file or directory` | 메인 저장소에서 위의 최초 Python 환경 준비 실행. 다른 작업공간의 `.venv`는 별도임 |
| `ModuleNotFoundError: numpy` / `No module named PIL` | 메인 저장소에서 `.venv/bin/python -m pip install numpy Pillow` 후 같은 Python으로 실행 |
| 스콜·하티 폴더에서 `./start_bot.sh`가 없음 | 이 봇은 Python 방식. 루트에서 `.venv/bin/python skoll-hati/bot.py run 20` 사용 |

다른 폴더로 직접 이동할 때도 절대경로를 사용할 수 있다.

```sh
cd "/Users/hyeonwoo/orca/7ds-auto-bots"                      # 저장소 루트
cd "/Users/hyeonwoo/orca/7ds-auto-bots/hraesvelgr"            # 흐레스벨그
cd "/Users/hyeonwoo/orca/7ds-auto-bots/eikthyrnir"            # 에이크 4층
cd "/Users/hyeonwoo/orca/7ds-auto-bots/eikthyrnir/farm"       # 에이크 수급
cd "/Users/hyeonwoo/orca/7ds-auto-bots/ratatoskr"             # 라타토스크
cd "/Users/hyeonwoo/orca/7ds-auto-bots/surt"                  # 수르트
```

## 시작 전 (공통)

- BlueStacks Air: 디스플레이 **세로 1080×1920**, 설정 → 고급 → **Android Debug Bridge 켜기**.
- `brew install mono android-platform-tools` (한 번만).
- 아래 Python 명령 표는 **저장소 루트 기준**이다. C# 스크립트는 각 봇 폴더 안에서 실행하거나, 아래에 적힌 루트용 `bash 폴더/스크립트` 명령을 사용한다.
- 진행 상황: `tail -f log.txt` (턴마다 인식 결과·행동·이유). C# 서버의 명령 응답은 `out.txt`, 초월 마수전 Python 봇의 회차별 결과는 `results.json`에 남는다.
- 봇은 한 번에 하나만 돌린다(게임 화면이 하나뿐). 다른 봇을 켜기 전에 C# 봇은 `./stop_bot.sh quit`, 초월 마수전 Python 봇은 `touch stop`으로 종료하고 로그에서 종료를 확인한다.
- 기믹 전투용 팀과 AUTO 꺼짐/잠금을 확인하고 시작한다. **에이크 1~3층 수급과 라타토스크 여신 덱 1층·2층 1/3페이즈에서 AUTO 사용**. 구매·다이아는 쓰지 않고 무료 행동력 물약만 쓴다. 한 층에서 3번 연속 지면 멈춘다. 예외: 스콜·하티/흐레스벨그 4층은 지정 횟수까지 계속 진행하며, 라타토스크는 계속 재도전한다.

---

## 라타토스크 (`ratatoskr/`) — 1~3층 루프

```
cd /Users/hyeonwoo/orca/7ds-auto-bots/ratatoskr
```
### 마엘&에스카노르 · 엘리자베스 · 엘라테 · 류드시엘

라타토스크 층 목록에서 이 순서로 편성한 뒤 실행한다. Python 3, numpy, Pillow가 필요하다. 실행한 터미널은 열어 둔다.

| 명령 | 동작 |
|---|---|
| `./goddess.sh --check` | 화면 판독만 수행. 목록과 편성이 맞으면 `list True` |
| `./goddess.sh 1` | 1층부터 3층까지 한 바퀴. 숫자는 완료할 루프 수 |
| `./goddess.sh 1 2` | 2층이 열린 **목록**에서 2층부터 3층까지 |
| `./goddess.sh 1 3` | 3층이 열린 **목록**에서 3층만 |
| `./stop_bot.sh` | 다른 터미널에서 정지 요청. 실행 창에서는 Ctrl+C |
| `tail -f log.txt` | 층·페이즈·AUTO 전환·카드·시도 확인 |

1층은 AUTO, 2층은 2페이즈만 수동, 3층은 모두 수동이다. 수동 구간은 봇이 직접 조준하고 카드를 선택한다. 무료 행동력 물약을 필요할 때만 한 개씩 사용한다(기본 최대 6개, `MAX_POTIONS=0 ./goddess.sh 1`로 사용 금지). 전투 실패 시 같은 층을 재도전한다. 화면을 확인하지 못하면 정지한다. 마지막 승리 화면은 남긴다. 같은 게임에서 다른 봇과 함께 실행하지 않는다.

### 오딘 덱 전용 기존 C# 서버

루트에서 폴더 이동 없이 실행하려면 `bash ratatoskr/start_bot.sh 3 0 1`, 완전 정지는 `bash ratatoskr/stop_bot.sh quit`을 사용한다.

덱: 오딘·가웨인·요르문간드·티르. 3층 클리어 → 자동 초기화 → 파티 등록 → 다음 회차.

| 명령 | 동작 |
|---|---|
| `./start_bot.sh 3 0 1` | **층 목록 화면에서 시작**, 3회 반복. 서버가 없으면 빌드·실행까지 한다 |
| `./start_bot.sh 3 2 1` | 이미 **2층 전투 중(1페이즈)**에서 이어서 시작 (인자: 횟수 층 페이즈) |
| `./start_bot.sh 2 2 0` | 2층 **층 목록**에서 2층부터 입장 (페이즈 0 = 목록 화면, 물약 안 씀) |
| `./stop_bot.sh` | 진행 정지 (서버는 대기 상태로 남음) |
| `./stop_bot.sh quit` | 서버까지 완전 종료 |
| `./dev_serve.sh` | 빌드 + 서버 새로 시작 (진행 기록 `run.state`는 지움). 코드 수정 후 |
| `./dev_serve.sh recover` | 빌드 + 진행 중이던 회차를 `run.state`에서 이어서 |
| `./recover_bot.sh` | 감시기까지 꺼졌을 때 `run.state`에서 이어서 다시 띄우기 |

**자동 복구:** 서버는 launchd 작업(`com.7ds.ratatoskr`)으로 떠서 터미널을 닫아도 꺼지지 않는다.
서버가 진행 중에 사라지면 감시기(`tools/supervise.sh`)가 같은 회차·층·페이즈·연패 수로 최대 3번 다시 띄운다
(`log.txt`의 `supervise:` 줄). 정지·완료면 복구하지 않는다.

**`cmd.txt` 직접 명령** (서버가 떠 있을 때, 마지막 줄이 `end`):
```
printf 'id 1\ndetect\nend\n' > cmd.txt     # 지금 화면 인식 결과 → out.txt
printf 'id 2\nsnap 이름\nend\n' > cmd.txt   # 화면을 frames/이름.png로 저장
printf 'id 3\nrun 3 0 1\nend\n' > cmd.txt   # start_bot.sh와 같은 run
```
그 밖에 `stop`, `quit`, `reload`(재빌드·재시작), `giveup`(전투 포기), `potion`, `tap x y`, `swipe x1 y1 x2 y2 [ms]`.

**오프라인 테스트** (화면 없이 판단만):
```
RB_FP=3,2 DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib mono RatBot.exe test frames/x.png   # 층,페이즈
```

**참고:** 루프마다 무료 물약 1개를 쓴다. 회차 사이 초기화 중에 멈췄다면 층 목록에서 직접 `초기화`를 누른 뒤 `./start_bot.sh N 0 1`.
상세: `ratatoskr/CLAUDE.md`

---

## 수르트 & 태초의 불꽃 (`surt/`) — 1층 반복

```
cd /Users/hyeonwoo/orca/7ds-auto-bots/surt
```
루트에서 폴더 이동 없이 실행하려면 `bash surt/start_bot.sh 1 1`, 완전 정지는 `bash surt/stop_bot.sh quit`을 사용한다. 현재 운용 대상은 **1층**이며 2·3층 선택은 미검증이다.

덱: 조커·퀸·바이올렛·나시엔스. 시작 화면은 1층 화살표가 있는 층 목록.

| 명령 | 동작 |
|---|---|
| `./start_bot.sh 20 1` | 1층 20회 반복 (인자: 횟수, 최고 층 1~3). 생략하면 20회·1층. 서버가 없으면 빌드·실행까지 |
| `./start_bot.sh 1 1` | 1층 1회만 |
| `./stop_bot.sh` | 진행 정지 |
| `./stop_bot.sh quit` | 서버 종료 |
| `./dev_serve.sh` | 빌드 + 서버·감시기 새로 시작 |
| `./recover_bot.sh` | 꺼진 봇을 `run.state`에서 이어서 (새로 빌드하지 않음, 회차·연패 유지) |
| `./test_frames.sh` | 저장된 화면으로 오프라인 판정 테스트 |

**`cmd.txt` 직접 명령:** `printf 'run 1 1 resume\nend\n' > cmd.txt` — 이미 1층 전투 안에 있을 때 한 회 이어서.

**자동 복구:** 서버가 사라지고 `run.state`가 남아 있으면 감시기(`tools/supervise.py`)가 최대 3번 다시 띄운다.

**오프라인 테스트:**
```
DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib mono SurtBot.exe test frames/x.png
```
상세: `surt/CLAUDE.md`

---

## 초월의 마수전 4층 — 보스별 실행·정지 명령

아래 모든 명령은 다음 위치에서 실행한다. Python 환경 준비는 맨 위의 스콜·하티 빠른 실행 절차와 같다.

```sh
cd "/Users/hyeonwoo/orca/7ds-auto-bots"
```

게임에서 **실행할 보스의 목록/4층 입장 화면**을 열고 해당 전용 팀을 등록해 둔다. 진행 중인 같은 보스의 4층 전투도 이어 진행할 수 있다. 스콜·하티와 흐레스벨그는 여기서 전용 팀을 직접 준비하며, 에이크는 추천팀 2번 복원과 재화 부족 시 수급 전환을 처리한다. 한 번에 한 보스만 실행한다.

| 보스 | 1회 도전 | 최대 20회 도전 | 정지 요청(다른 터미널) |
|---|---|---|---|
| 스콜과 하티 | `.venv/bin/python -u skoll-hati/bot.py run 1` | `.venv/bin/python -u skoll-hati/bot.py run 20` | `touch skoll-hati/stop` |
| 흐레스벨그 | `.venv/bin/python -u hraesvelgr/bot.py run 1` | `.venv/bin/python -u hraesvelgr/bot.py run 20` | `touch hraesvelgr/stop` |
| 에이크쉬르니르 | `.venv/bin/python -u eikthyrnir/bot.py run 1` | `.venv/bin/python -u eikthyrnir/bot.py run 20` | `touch eikthyrnir/stop` |

`run N`의 `N`은 **승리 보장 횟수가 아닌 최대 도전 횟수**다. 실패·포기도 포함하고, 횟수를 생략하면 기본 5회다. 3연속 실패, 물약 한도, 미확인 화면 등으로 일찍 끝날 수 있다. 새 4층 `run`은 해당 봇의 기존 `stop` 파일을 지운 뒤 시작한다. `log.txt`의 `끝: 승 … 패 …`로 종료를 확인한다. 정지 요청은 다음 확인 지점에서 처리하며 게임의 전투 포기를 뜻하지 않는다.

### 진행 로그와 저장 기록

아래 중 **실행 중인 보스에 해당하는 한 줄**을 다른 터미널에서 사용한다. `tail -f`에서 Ctrl+C를 누르면 로그 보기만 종료된다. 실제 봇 정지는 위의 `touch .../stop`이다.

```sh
tail -f skoll-hati/log.txt
tail -f hraesvelgr/log.txt
tail -f eikthyrnir/log.txt
```

| 파일/폴더 | 내용 |
|---|---|
| `<보스>/log.txt` | 회차·페이즈·인식한 카드·행동·정지 이유 |
| `<보스>/results.json` | 완료한 시도의 시각, `win`/`lose`/`giveup`/`stuck`, 보상 기록 연결 |
| `<보스>/rewards.jsonl` | 실제 읽힌 획득 재화·수량·판독 상태·원본 경로 |
| `<보스>/frames/` | 결과 및 정지·오류 캡처 |
| `<보스>/frames/rewards/` | 보상이 펼쳐진 승리 화면 원본 |

### 터미널을 점유하지 않고 실행하기

루트에서 스콜·하티 최대 20회를 백그라운드로 실행하는 예다. **앞에서 이미 실행했다면 중복 실행하지 않는다.**

```sh
nohup .venv/bin/python -u skoll-hati/bot.py run 20 > skoll-hati/run_console.txt 2>&1 < /dev/null &
```

`run_console.txt`는 이번 실행의 터미널 출력이며 위 명령은 기존 내용을 덮어쓴다. 누적 진행 로그는 `log.txt`에 남는다. 중지는 동일하게 `touch skoll-hati/stop`. 다른 보스는 명령의 `skoll-hati` 두 곳을 해당 폴더 이름으로 바꾼다. `nohup`은 터미널 종료에 대비하는 방법이며 맥의 잠자기나 게임 자체 정지를 방지하는 설정은 아니다.

### 물약 한도·3연패·이어 실행

4층 Python 봇의 무료 행동력 물약 한도는 기본 **한 실행 6개**다. 다음처럼 그 실행에만 변경할 수 있다. `0`이면 물약 없이 진행하다 행동력이 부족할 때 정지한다.

```sh
MAX_POTIONS=0 .venv/bin/python -u skoll-hati/bot.py run 3
MAX_POTIONS=6 .venv/bin/python -u hraesvelgr/bot.py run 20
```

스콜·하티/흐레스벨그 4층은 **3연패 종료 없이 지정 횟수까지 진행**한다(사용자 2026-12-29). 수동 중지·보유 재료/행동력 부족·화면 복구 실패에 의한 종료는 유지한다. 에이크 4층은 이전 실행의 마지막 연패도 이어서 검사한다. 에이크의 문제를 수정하거나 팀을 재정비한 뒤 **새 묶음으로 다시 시도할 때만** 아래 옵션을 사용한다. 이전 승패 기록은 보존하고 시작 연패만 한 번 0으로 한다. 이번 실행에서 다시 3연패하면 멈춘다. 이 옵션은 스콜·하티/흐레스벨그용이 아니다.

```sh
.venv/bin/python -u eikthyrnir/bot.py run 20 --new-batch
```

### 에이크 1~3층 수급과 4층 자동 복귀

4층 실행 중 Normal 잠금 창에서 강물의 근원이 **확실한 0개**이면 수급팀·인연 복원 → 1~3층 AUTO → 진행 초기화 → **추천팀 2번** 복원 → 4층 재입장으로 전환한다. 재고를 읽지 못하면 추정하지 않고 정지한다. 별도 전환 옵션 없이 위의 에이크 4층 명령을 쓰면 된다.

수급만 따로 돌릴 때:

```sh
# 이전에 수급을 정지한 파일이 있으면 제거한 뒤 시작
rm -f eikthyrnir/farm/stop
.venv/bin/python -u eikthyrnir/farm/bot.py run 1
```

`1`은 **1→2→3층 한 바퀴**다. 독립 수급은 한 명령에 1~5바퀴를 지정한다. 독립 실행은 수급을 마치고 종료하며, 4층 명령으로 호출된 수급은 4층으로 복귀한다.

```sh
# 독립 수급만 정지
touch eikthyrnir/farm/stop
# 4층 명령에 연결된 수급/복귀까지 정지
touch eikthyrnir/stop
# 독립 수급 진행 확인
tail -f eikthyrnir/farm/log.txt
```

연결 수급은 4층의 물약 예산과 정지 파일을 공유하며 한 4층 실행에서 최대 20바퀴다. 수급은 층별 3연패를 과거 기록과 이어 검사한다. 수급 기록은 `eikthyrnir/farm/results.json`·`rewards.jsonl`에 따로 저장되어 4층 승률과 섞이지 않는다. 첫 보상은 반복 지급되지 않았고, 실기 두 번째 바퀴에서는 3층 일반 보상으로 강물의 근원 1개를 얻었다. 매 바퀴 첫 보상 6개를 더 얻는 것으로 계산하지 않는다.

### 현재 화면 인식 / 저장 캡처 검사

`now`는 실제 게임을 캡처하고 `test`는 저장 파일만 읽는다. 아래는 사용 예이며, 봇이 정지한 상태에서 실행한다. `test`의 이미지 경로는 실제 캡처 파일로 바꾼다.

```sh
.venv/bin/python skoll-hati/bot.py now
.venv/bin/python hraesvelgr/bot.py now
.venv/bin/python eikthyrnir/bot.py now
.venv/bin/python skoll-hati/bot.py test skoll-hati/frames/example.png
```

봇 실행 중에 다른 `run`, `now`, ADB 조작을 동시에 시작하지 않는다. `mk`는 원본 녹화에서 템플릿을 다시 만드는 개발 명령이므로 일반 실행에 필요 없다. Python 봇은 실행할 때 소스를 읽으므로 별도 재빌드가 필요 없고, 실행 중인 프로세스는 정지 후 다시 시작해야 수정 내용이 적용된다.

상세: [스콜·하티](skoll-hati/CLAUDE.md) · [흐레스벨그](hraesvelgr/CLAUDE.md) · [에이크 4층](eikthyrnir/CLAUDE.md) · [에이크 수급](eikthyrnir/farm/CLAUDE.md).

## 승률·획득 재화 확인 (게임 조작 없음)

저장소 루트에서 실행한다. 보상 집계에는 C# 마수전과 에이크 1~3층 수급 기록도 포함된다.

```sh
.venv/bin/python tools/boss_results.py --recent 20
.venv/bin/python tools/reward_report.py
.venv/bin/python tools/reward_report.py --csv /tmp/7ds-rewards.csv
```

승률은 기록된 시도 중 승리 비율이다. 보상은 실제 판독된 **누적 획득량**이며 잠금 해제·성물 제작/강화 등으로 소비한 수량을 차감한 현재 재고와 다르다. 미확인 항목은 원본을 보관하고 집계에서 제외한다. `review`가 남은 항목 재판독은 해당 봇을 멈춘 뒤 진행한다.

```sh
.venv/bin/python tools/reward_report.py --recheck skoll-hati
.venv/bin/python tools/reward_report.py --drain surt
```

[보상 기록·재판독 상세](docs/reward-tracking.md).

---

## 일일 퀘스트 (`daily/`) — 하루 루틴 자동

```
cd /Users/hyeonwoo/orca/7ds-auto-bots/daily
```
매출 정산 → 기사단 출석 → 사라스 6층 소탕 → 순찰대 → 소환전·섬멸전 6종(인듀라 Extreme, 나머지 Hell, 첫 줄 추천 AI 초대) → 할인 식재료 → 친구 코인 → 일일 임무 확인.
주점(메인) 화면에서 시작. Python3 + numpy + Pillow.

| 명령 | 동작 |
|---|---|
| `./run.sh` | 전체 실행. 오늘 이미 끝낸 작업은 건너뜀(`state/날짜.json`) |
| `./run.sh --only guild,friends` | 고른 작업만 (sales, ale, guild, gacha, sarasu, patrol, annihil, ingredients, friends, mission) |
| `./run.sh --only annihil` | 섬멸전 순회 후 오늘 승리 기록이 있으면 할인 식재료 구매 |
| `./run.sh --only ingredients` | 오늘 섬멸전 승리 후 미구매 마을만 방문. 정가 또는 수량·금액 불일치 시 중단 |
| `./run.sh --dry` | 시험 실행: 소탕 시작·섬멸전 진행 직전에 취소 |
| `./run.sh --force` | 오늘 기록 무시하고 다시 |
| `./stop.sh` | 멈추기 (또는 실행 창에서 Ctrl+C) |
| `python3 daily_bot.py detect` | 지금 화면에서 인식되는 것 |

섬멸전 승리 후 1시간 동안 바냐·달말리·역참 타라·바이젤·오단·리오네스 성에서 식재료를 마을별 7종 × 20개씩 구매한다. 일괄구매 금액은 **마을당 28만 골드, 총 168만 골드**다. 다이아는 쓰지 않는다. `--force`도 당일 구매 기록을 유지한다. `--dry`는 결제하지 않는다.

진행: `tail -f log.txt`, 막힌 화면은 `frames/`. 상세: `daily/CLAUDE.md`

**화면 녹화 도구** (새 루틴 가르칠 때): `python3 tools/record.py daily/rec/이름` — 화면이 바뀔 때마다 캡처 + 탭 위치 기록, Ctrl+C로 끝.

---

## 공통 도구 (`tools/`)

```
cd /Users/hyeonwoo/orca/7ds-auto-bots/tools
```

| 명령 | 동작 |
|---|---|
| `./ar-dismiss.sh` | 직접 플레이할 때 "AR 설치" 안내창을 1초마다 자동으로 닫기 |

**ADB 확인:** `/Applications/BlueStacks.app/Contents/MacOS/hd-adb -s 127.0.0.1:5555 shell echo hi`
(포트가 다르면 `export RB_SERIAL=127.0.0.1:<포트>`)


## 성물 자동 강화 (`relic/`)

영웅 상세 화면에서 시작해 현재 영웅부터 목록 순서대로 소유 성물을 확인한다. 일반·고대 성물은 정보만 선택하며 장착/제작/구매/교환은 하지 않는다. 최대 강화·재료 부족·강화 미개방은 건너뛴다. 재료와 골드가 확인되지 않거나 강화 결과가 불명확하면 소비를 반복하지 않고 중지한다.

```bash
# 확인만: 재화 소비 없음
bash relic/run.sh scan --max-heroes 5

# 자동 강화: 골드 사용 1억 이하, 1천만 보존, 최대 300명/300회/120분
bash relic/run.sh run

# 중지
 touch relic/stop
```

실행 옵션·다시 시작·기록 확인: [성물 강화 봇](relic/README.md). 골드 한도는 `--gold-budget`, 보존 골드는 `--reserve-gold`, 최대 강화 횟수는 `--max-upgrades`로 지정한다.
