# 7ds-auto-bots

일곱 개의 대죄 GRAND CROSS 마수전 자동 전투 봇 모음 (BlueStacks + ADB + 이미지 인식, C#·Python).

- `ratatoskr/` — 라타토스크 1~3층 루프 봇
- `surt/` — 수르트 & 태초의 불꽃 1층 반복 봇
- `skoll-hati/` — 초월의 스콜과 하티 4층 봇
- `hraesvelgr/` — 초월의 흐레스벨그 4층 봇
- `eikthyrnir/` — 초월의 에이크쉬르니르 4층 봇
- `pybattle/` — 초월 마수전 Python 봇 공통 코드
- `docs/bosses.md` — 보스별 기믹·공략 정리
- 작업 규칙과 로드맵: `CLAUDE.md`

## 초월 4층 성공률 집계

`python3 tools/boss_results.py`로 보스별 누적 승/시도, 성공률, 패배·포기·정지 횟수와 최근 3회 결과를 확인한다(게임 조작 없음).
여러 작업공간의 기록을 합치려면 `python3 tools/boss_results.py ../claude .`처럼 저장소 루트를 나열한다.
같은 시각·결과의 복사 기록은 중복 제외한다. `--recent 10`으로 최근 표본 수를 바꿀 수 있다.
성공률의 분모에는 포기·정지도 포함하며, 결과가 기록되지 않은 입장 실패는 제외한다. 개발 중 여러 버전의 누적 수치와 최신 테스트 수치는 구분해서 본다.

## 폴더로 바로 가기

```
cd /Users/hyeonwoo/orca/7ds-auto-bots             # 저장소 루트
cd /Users/hyeonwoo/orca/7ds-auto-bots/ratatoskr   # 라타토스크 봇
cd /Users/hyeonwoo/orca/7ds-auto-bots/surt        # 수르트 봇
open /Users/hyeonwoo/orca/7ds-auto-bots           # Finder로 열기
```

## 시작 전 (공통)

- BlueStacks Air: 디스플레이 **세로 1080×1920**, 설정 → 고급 → **Android Debug Bridge 켜기**.
- `brew install mono android-platform-tools` (한 번만).
- 명령은 **각 봇 폴더 안에서** 실행한다 (`cd ratatoskr` / `cd surt`). 초월 마수전은 아래 표처럼 저장소 루트에서도 실행할 수 있다.
- 진행 상황: `tail -f log.txt` (턴마다 인식 결과·행동·이유). C# 서버의 명령 응답은 `out.txt`, 초월 마수전 Python 봇의 회차별 결과는 `results.json`에 남는다.
- 봇은 한 번에 하나만 돌린다(게임 화면이 하나뿐). 다른 봇을 켜기 전에 C# 봇은 `./stop_bot.sh quit`, 초월 마수전 Python 봇은 `touch stop`으로 종료하고 로그에서 종료를 확인한다.
- AUTO는 꺼 두고 시작. 구매·다이아는 쓰지 않고 무료 행동력 물약만 쓴다. 한 층에서 3번 연속 지면 멈춘다(라타토스크는 예외: 계속 재도전).

---

## 라타토스크 (`ratatoskr/`) — 1~3층 루프

```
cd /Users/hyeonwoo/orca/7ds-auto-bots/ratatoskr
```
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

## 초월의 마수전 4층 — 스콜과 하티·흐레스벨그·에이크쉬르니르

Python 3와 `numpy`, `Pillow`가 필요하다. 아래 설치는 저장소 루트에서 한 번 실행한다.

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install numpy Pillow
```

각 보스의 4층 입장 화면 또는 진행 중인 전투에서 시작한다. 파티와 기믹은 각 폴더의 `CLAUDE.md`를 확인한다. 아래 명령은 저장소 루트 기준이며 한 번에 한 보스만 실행한다.

| 보스 | 3회 도전 명령 | 상세 |
|---|---|---|
| 스콜과 하티 | `python3 skoll-hati/bot.py run 3` | [설정·기믹](skoll-hati/CLAUDE.md) |
| 흐레스벨그 | `python3 hraesvelgr/bot.py run 3` | [설정·기믹](hraesvelgr/CLAUDE.md) |
| 에이크쉬르니르 | `python3 eikthyrnir/bot.py run 3` | [설정·기믹](eikthyrnir/CLAUDE.md) |

`3`은 승리·패배·포기를 포함한 최대 도전 횟수다. 횟수를 생략하면 5회이며, 3회 연속 실패나 복구할 수 없는 화면에서 일찍 종료할 수 있다. 세 보스 모두 실전 개선 중이다.

각 보스 폴더에서도 다음처럼 실행할 수 있다.

```sh
cd eikthyrnir                 # 또는 skoll-hati, hraesvelgr
python3 bot.py run 3          # 4층 최대 3회 도전
python3 bot.py now            # 현재 게임 화면 판정(ADB 사용)
python3 bot.py test frames/example.png  # 저장된 캡처 판정(오프라인)
tail -f log.txt               # 다른 터미널에서 진행 확인
touch stop                   # 다른 터미널에서 봇 정지 요청
```

새 `run`은 기존 `stop` 파일을 지운 뒤 시작한다. 종료는 `log.txt`의 `끝: 승 … 패 …`로 확인한다. `results.json`에 시각과 `win`·`lose`·`giveup`·`stuck`이 누적되고, 결과·정지 화면은 `frames/`에 저장된다. 봇이 켜진 동안 `now` 등 다른 ADB 명령을 동시에 실행하지 않는다. 4층 재입장 시 잠금 해제에는 보유한 황혼의 근원 1개가 사용될 수 있다. `mk` 명령은 원본 녹화에서 템플릿을 재생성하므로 녹화 자료가 있는 개발 작업에서만 사용한다.

---

## 일일 퀘스트 (`daily/`) — 하루 루틴 자동

```
cd /Users/hyeonwoo/orca/7ds-auto-bots/daily
```
매출 정산 → 기사단 출석 → 사라스 6층 소탕 → 순찰대 → 소환전·섬멸전 6종(인듀라 Extreme, 나머지 Hell, 첫 줄 추천 AI 초대) → 친구 코인 → 일일 임무 확인.
주점(메인) 화면에서 시작. Python3 + numpy + Pillow.

| 명령 | 동작 |
|---|---|
| `./run.sh` | 전체 실행. 오늘 이미 끝낸 작업은 건너뜀(`state/날짜.json`) |
| `./run.sh --only guild,friends` | 고른 작업만 (sales, guild, sarasu, patrol, annihil, friends, mission) |
| `./run.sh --dry` | 시험 실행: 소탕 시작·섬멸전 진행 직전에 취소 |
| `./run.sh --force` | 오늘 기록 무시하고 다시 |
| `./stop.sh` | 멈추기 (또는 실행 창에서 Ctrl+C) |
| `python3 daily_bot.py detect` | 지금 화면에서 인식되는 것 |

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
