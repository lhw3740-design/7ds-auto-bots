# 7ds-auto-bots — 일곱 개의 대죄 GRAND CROSS 마수전 자동 전투 봇 모음

BlueStacks 화면을 ADB로 캡처해 이미지 인식으로 마수전을 자동 진행하는 봇들. **마수전(보스)마다 폴더를 나눠서** 만든다.
보스별 기믹·공략: @docs/bosses.md · 초월(4층) 상세: `docs/transcend-4f.md` · 니드호그 상세: `docs/nidhoggr.md`

## 저장소 구성

| 폴더 | 내용 | 상태 |
|---|---|---|
| `ratatoskr/` | 라타토스크 1~3층 루프 봇 (여신 Python, 오딘 C#) — 상세는 `ratatoskr/CLAUDE.md` | 동작함. 3층 성공률 개선 중 |
| `surt/` | 수르트 & 태초의 불꽃 1층 반복 봇 — 상세는 `surt/CLAUDE.md` | 반복 루프·화면 인식·전략·좌표 연결, 오프라인 테스트 통과. **실전 검증 전** |
| `daily/` | 일일 퀘스트 봇 (Python, 사용자 녹화 루틴 재현) — 상세는 `daily/CLAUDE.md` | 탐색은 실기 확인, 소모·전투 부분은 실전 확인 전 |
| `skoll-hati/` | 초월의 스콜과 하티(4층) 봇 — 상세는 `skoll-hati/CLAUDE.md` | Python 봇 구현, 실전 개선 중 |
| `hraesvelgr/` | 초월의 흐레스벨그(4층) 봇 — 상세는 `hraesvelgr/CLAUDE.md` | Python 봇 구현, 실전 개선 중 |
| `eikthyrnir/` | 초월의 에이크쉬르니르(4층) 봇 — 상세는 `eikthyrnir/CLAUDE.md` | Python 봇 구현, 실전 개선 중 |
| `relic/` | 소유 성물 자동 강화 — 현재 영웅부터 목록 순서, 일반·고대 정보 확인 | 제작·강화 보고서/재개 지원, 실제 강화 성공·골드 감소 검증 |
| `docs/bosses.md` | 모든 보스 기믹·공략 정리 ([사용자 확인] / [웹] 구분) | |
| `docs/nidhoggr.md` | 니드호그 1~3층 기믹·최신 추천 덱·봇 메모 (2026-12-19 조사) | |
| `docs/transcend-4f.md` | 흐레스벨그·에이크쉬르니르·스콜과 하티 **초월 4층** 상세 (2026-12-19 조사) | |

앞으로 추가 예정: `nidhoggr/`(1~3층 루프), 그리고 아래 `auto-loop/`.

### 보상 추적
- 수르트·라타토스크·초월 4층 세 봇은 결과 확인 전에 보상과 원본을 기록한다. 집계·환경·미확인 항목은 `docs/reward-tracking.md` 참고.
- `python3 tools/reward_report.py`로 보스/층/아이템별 실제 획득량을 집계한다. 소비량은 제외하므로 재고와는 다르다.

### 공통 코드와 빌드
- `common/`: ADB 래퍼와 AR 설치 안내 감지, `serve` 명령 파일 루프, 로그, 카드 템플릿·슬롯 인식, 기존 물약·입장·결과·정보창·파티 등록 처리.
- `surt/`: `run [N=20] [maxFloor=1]`. 좌표는 `Contracts.cs`의 `Layout`, 인식은 `SurtVision.Read`, 전투 판단은 `ISurtStrategy.Decide(Scene)`에 연결한다.
- 보스 폴더: 보스별 판단(`Decide`)과 그 보스 전용 인식, 덱별 카드 템플릿(`cards.txt`)
- 빌드: `csc`/`mcs`에 `../common/*.cs *.cs`를 같이 넘기면 된다(외부 패키지 없음, C# 5 문법 유지).

## 꼭 지킬 규칙 (사용자 요청 — 모든 봇 공통)
- **본캐 계정.** 계정 정지 위험을 알고 조금씩만 돌린다. 24시간 무한 반복 같은 기능은 만들지 않는다.
- **구매·다이아 사용 금지.** 무료 행동력 물약만 쓴다.
- 기믹 전투 봇은 AUTO 버튼을 건드리지 않는다(사용자가 꺼 둔 상태로 시작). 예외: 에이크 1~3층 수급은 게임 AUTO를 켜고 사용하며 4층 복귀 시 AUTO 잠금/꺼짐을 확인한다(사용자 승인 2026-12-28). 라타토스크 여신 덱은 1층 및 2층 1·3페이즈에 AUTO 사용(사용자 승인 2027-01-02). 기존 오딘 덱은 켜진 AUTO를 끄기만 한다(사용자 승인 2026-12-07, `ratatoskr/CLAUDE.md`).
- 한 층에서 **3번 연속 실패하면 멈춘다.** 예외: **스콜·하티 4층과 흐레스벨그 4층은 연패로 중지하지 않고 지정 횟수까지 진행**한다(사용자 2026-12-29). 라타토스크는 운으로 지는 일이 많아 이 규칙을 뺐다(사용자 2026-12-10) — 행동력이 떨어져 입장 못 하면 멈춤.
- 사용자가 실제 게임에서 확인한 규칙([사용자 확인])이 웹 공략보다 우선. 추측으로 넣은 규칙은 이유를 주석에 남긴다.

## 실행 환경 (2026-12부터 맥북)
- **BlueStacks Air (Apple Silicon 맥)**. 설정에서 **디스플레이 = 세로 1080×1920**, **고급 → Android Debug Bridge 켜기**.
  봇 좌표가 전부 1080×1920 세로 기준이라 해상도가 다르면 안 맞는다.
- `brew install mono android-platform-tools` → 봇 폴더에서 `./dev_serve.sh`(Mono `mcs`로 빌드 + 서버), `./start_bot.sh 20 0 1`, `./stop_bot.sh`.
- **adb 연결 문제 (2026-12-03):** `connect`·`devices`까지 되는데 `shell`·`install`이 `error: closed`로 실패한 원인은
  BlueStacks Air 설정 → Advanced → **Android Debug Bridge 토글이 꺼져 있었던 것**(켜고 Save changes 함) → 이후 hd-adb로 `shell echo hi` 정상 동작 확인.
  adb는 블루스택 내장 `/Applications/BlueStacks.app/Contents/MacOS/hd-adb`를 먼저 쓰도록 해 둠(Homebrew adb와 같은 포트 5037이라 섞어 쓰지 말 것).
- 전투 입장 직후 게임이 "Google Play Services for AR" 설치 화면(플레이 스토어)으로 넘어가는 경우가 있다 → 봇은 이 화면을 감지하면
  뒤로가기(`input keyevent 4`)로 복귀해야 한다.
  공식 ARCore 1.57.0 APK를 직접 설치하려 했지만 `INSTALL_FAILED_INVALID_APK: Failed to prepare for install`로 실패(블루스택 에어가 막는 것으로 보임).
  1.44.0도 설치 안 됨(앱 목록에 없음). 게임 카메라 권한은 원래 꺼져 있어 무관.
  2026-12-03 사용자가 플레이 스토어를 끔(`hd-adb shell pm disable-user --user 0 com.android.vending`, 되돌리기: `pm enable com.android.vending`)
  → 플레이 스토어로 넘어가지는 않지만 전투 입장 때 게임 안에 **작은 AR 설치 안내 창**이 뜬다. 봇은 이 창을 감지해 닫아야 한다(취소/뒤로가기).
  플레이 스토어가 꺼져 있는 동안 게임 업데이트·결제 불가 → 업데이트 때 다시 켤 것.
  설치 실패 원인(logcat): `PackageManager: The package [ com.google.ar.core v... ] ... has not been validated for this platform`
  → 블루스택 에어가 com.google.ar.core 이름을 막음(다른 이름의 빈 APK는 정상 설치됨, 안드로이드 13). 가짜 스텁(`tools/arcore-stub/`)도 같은 이유로 막힘.
  **봇 감지 방법:** 이 안내 창은 게임 프로세스 안의 액티비티 `com.netmarble.nanakr/com.google.ar.core.InstallActivity`다.
  `adb shell dumpsys activity activities | grep -E "topResumedActivity|mResumedActivity"`에 InstallActivity가 보이면 뒤로가기(`input keyevent 4`)로 닫는다
  (닫으면 게임 로그에 UnavailableUserDeclinedInstallationException이 찍히고 전투는 정상 진행). 게임 패키지: `com.netmarble.nanakr`.
  버전 번호를 1·2000000000으로 바꾼 스텁도 모두 같은 이유로 막힘 → 설치로는 해결 불가 확정.
  직접 플레이용 자동 닫기 스크립트: `tools/ar-dismiss.sh` (1초마다 확인).
  2026-12-14: 플레이 스토어가 켜진 상태에서 스토어 AR 페이지로 넘어간 4초 사이 안드로이드가 게임을 백그라운드 CPU 초과(phantom 프로세스)로 죽임
  → 사용자 승인으로 `hd-adb shell settings put global settings_enable_monitor_phantom_procs false` (되돌리기: `true`).
- ADB 포트가 5555가 아니면 `export RB_SERIAL=127.0.0.1:<포트>`, adb 위치가 특이하면 `export RB_ADB=...`.
- 윈도우(BlueStacks 5)용 `.bat`도 그대로 남아 있다(`csc`로 빌드).
- 맥에서 **처음 실행할 때는 반드시 `snap` 명령으로 화면을 떠서 인식부터 확인**한다. 카드·화면 판별 기준값(`cards.txt` 등)은
  윈도우 BlueStacks 화면에서 뽑은 것이라, BlueStacks Air 렌더링이 다르면 다시 잡아야 한다.
- **BlueStacks Air에는 내장 매크로 기능이 없다**(사용자 확인). 윈도우에서 매크로로 돌리던 흐레스벨그·스콜과 하티 1~3층 반복도
  이제 봇이 맡아야 한다 → 아래 `auto-loop/`.
  (2026-12-01 사용자 계획: 윈도우 BlueStacks 5 내장 매크로로 필요한 재화를 먼저 다 모은 뒤, 맥북에서 auto-loop 봇 제작 시작)

## 로드맵 (사용자 우선순위)
1. **수르트 1층 반복** (`surt/`) — 스펙 때문에 1층만. 설계 메모는 `ratatoskr/CLAUDE.md` 4장, 기믹은 `docs/bosses.md` 1장.
   시작 전에 사용자에게 받을 것: 파티 4명과 스킬 타입, 1층 재도전 흐름(바로 재입장 가능? 매번 초기화?), 타입 제시·룬 스펠 스크린샷.
2. **auto-loop/ (제안)** — 기믹 없이 AUTO로 깨지는 층(흐레스벨그·스콜과 하티 1~3층 등) 반복용 단순 봇:
   층 입장 → 물약 → 전투(AUTO, 사용자가 켜 둔 상태) → 결과 확인 → 다음 층/리셋. 매크로 대체. 만들기 전에 사용자에게 범위 확인.
3. 흐레스벨그 4층, 에이크쉬르니르 4층, 스콜과 하티 4층, 니드호그 1~3층 루프 (순서는 사용자와 정하기).
   4층 3종의 페이즈별 기믹·봇 판단 항목·제작 순서 제안은 `docs/transcend-4f.md`.
4. 라타토스크 3층 2페이즈 생존율 개선(현재 3층 성공률 약 11%, 패배 대부분이 2페이즈 식중독).

## 여러 에이전트(Claude Code + Codex, Orca)로 작업할 때
- 게임 화면과 ADB는 하나뿐. **봇 실행·화면 조작은 한 번에 한 에이전트만.** 나머지는 코드 수정과 오프라인 테스트
  (`RB_FP=3,2 mono RatBot.exe test frames/x.png`)만.
- 각자 worktree/브랜치에서 작업하고, 같은 파일을 동시에 고치지 않는다. 합치는 건 사용자가 고른다.
- 커밋 메시지는 한국어로 무엇을 왜 바꿨는지. 스냅샷·로그·exe는 커밋하지 않는다(`.gitignore`).
