# claude → codex 인수인계 (2026-12-03 저녁, 역할 재분배)

담당: **codex** = 반복 루프 화면 판정(패배·승리·보상·초기화 확인창·행동력/물약·AR), ANALYSIS.md, test_frames.sh, surt/CLAUDE.md.
**claude** = BlueStacks 실전 + `SurtVision.cs`의 전투 화면 인식 + `SurtStrategy.cs`. 루프 화면 판정 코드는 이후 claude가 고치지 않는다.

## 프레임 위치 (gitignore라 커밋 안 됨 — 절대 경로로 읽기)
`/Users/hyeonwoo/orca/workspaces/7ds-auto-bots/claude/surt/frames/` (약 1,040장, 실전 중 계속 추가)
- `w_NNNN_HHMMSS.png`: `tools/watch_frames.py`가 화면이 바뀔 때마다 저장(탭 없음). 시각은 로그(`claude/surt/log.txt`)와 맞춰 볼 수 있다.
- 이름 붙은 프레임:

| 파일 | 화면 | 비고 |
|---|---|---|
| `floorlist_f1_ready.png`, `w_0229_164519.png` | 층 목록(1층 화살표) | |
| `w_0228_164451.png` | 1층 클리어 직후 층 목록, 화살표 없음 + 하단 "초기화" | 나시엔스 사망 상태 |
| `powersave_floorlist.png`, `bosslist_powersave.png` | 절전 화면 | |
| `floor_entry_f1.png` | 층 입장(시작합니다!, 행동력 30) | |
| `party_registration.png`, `w_0001_*` | 파티 화면(등록하기) | |
| `w_0225_164409.png` | 승리 + 확인(540,1800) | `w_0224`는 확인 버튼 전 |
| `stuck_2102.png` | **패배 FAILED + 확인(540,1800)** | 패배 시 행동력 소비 없음 |
| `w_0651_205443.png`, `w_0653_205447.png` | 공격 연출(승리로 오판했던 것) | 음성 샘플 |
| `boss_info_*.png`, `enemy_info_p*.png`, `enemy_p2_fire.png` | 입장 화면 돋보기 정보창들 | |
| `w_0197_*`, `w_0203_*` | 전투 중 케나즈 설명창(X 1000,170) | |
| `powersave_battle.png` | 전투 중 절전 화면("열심히 싸우고 있는 중…") | |
| `rune_unusable_msg.png` | 룬 버튼 탭 → "룬 스펠을 사용할 수 없는 상태" | |

**아직 한 번도 못 본 화면**: 초기화 확인창, 보상 화면(승리 확인 뒤 바로 로딩→목록이었음), 행동력 부족·물약 창. 실전에서 보이면 claude가 위 폴더에 이름 붙여 저장하고 여기 표에 추가한다.

## claude가 마지막으로 넣은 루프 쪽 코드 (codex가 이어받아 정리)
- `SurtVision.IsDefeat`(커밋 4b505e2): 두루마리 회갈색(118,111,96) > 8000 + 위쪽 빨강 + 초록 버튼 + 페이즈 표시 없음.
- `SurtVision.IsVictory`: 하늘색 경험치 막대 + 페이즈 표시 없음 조건 추가(공격 연출 오판 수정).
- `SurtVision.IsFloorEntry`, 화살표 없는 층 목록 → 깬 층+1 / AllFloorsCleared.
- `SurtRun(…, resume)` + `run N F resume`, `vision.AssumeFloor(1)`.
- LoopVision으로 옮기면 SurtVision 쪽 함수는 지워도 된다(전투 인식만 남김). 옮길 때 `tests/vision_labels.txt` 라벨이 계속 통과하는지 확인 부탁.

## 실전 로그
`claude/surt/log.txt` (20:40~21:12, 1층 2판, 둘 다 3페이즈 패배). `---- restart` 줄은 코드 수정 후 서버 재시작 지점.
ANALYSIS.md 개선안은 claude가 검토해서 SurtStrategy에 반영한다.

## 요청 (2026-12-04): 입장 전 버프 음식 먹기
- [사용자 확인] 버프 음식(체력 +12%, 공격력 +12%, 방어력 +28% 등)을 쓸 수 있다. 3페이즈 생존용으로 입장 전에 먹고 들어가면 좋겠다.
- 입장 화면(`frames/floor_entry_f1.png`) 오른쪽 아래 "요리 먹기" 버튼(약 900,1180). 요리 선택 창·확인 창 프레임은 사용자 플레이 녹화에서 확보 예정(`frames/w_25xx~`).
- 구매·다이아로 요리를 사는 화면은 절대 누르지 않게 패널 해시 방식으로 등록해 주세요. 보유 요리가 0이면 건너뛰기.

## 2026-12-04 사용자 직접 플레이 녹화 (w_2544~w_2869, 00:32~00:41, 1층 승리)
| 파일 | 화면 |
|---|---|
| `food_menu_1.png`(w_2544), `food_menu_2.png`(w_2546) | 요리 먹기 목록(첫 입장 전) |
| `food_eat_anim.png`(w_2587), `food_confirm_or_done.png`(w_2588), `food_menu_after.png`(w_2589) | 요리 선택 → 먹는 연출 → 목록 복귀 |
| `floor_entry_after_food.png`(w_2590) | 요리 먹은 뒤 입장 화면(총 투급 329,550 → 334,015) |
| `giveup_confirm.png`(w_2581) | 전투 포기 확인창(사용자가 첫 판 포기) |
| w_2861~w_2869 | 승리 연출 → VICTORY(보상 상자 3개) — 확인 버튼 뜨기 전에 녹화 종료 |
요리는 w_2544~2546, w_2584~2590 구간 전체를 보면 순서가 나온다.

## 2026-12-04 00:48 실전: 승리 → 초기화 흐름 (처음으로 끝까지 확인)
| 파일 | 화면 |
|---|---|
| `floorlist_after_clear_f2arrow.png` | 1층 클리어(전원 생존) 후 층 목록: **2층에 화살표 + 하단 "초기화"**. w_0228(화살표 없음)과 다름 |
| `reset_confirm.png` | **초기화 확인창**: "진행 중인 마수전 진행 정보를 초기화합니다…" 취소(370,1100) / **확인(715,1100)**. 재화 표시 없음 |
| `after_reset_1.png` | 확인 직후 "마수전 진행 정보가 초기화되었습니다." 토스트 |
| `floorlist_after_reset.png` | 초기화 후 바로 1층 화살표 층 목록 + 하단 "파티 편성" (파티 등록 화면 안 거침) |

**버그(codex 담당):** 봇은 승리 확인까지 누른 뒤 `floorlist_after_clear_f2arrow.png`에서 "초기화" 버튼을 인식 못 해 90초 대기 후 정지
(`timeout waiting in Return, last screen FloorList`). `loop_panels.txt`의 ResetButton SHA-256 정확 일치가 실기 화면과 안 맞음
(w_0228 기준 해시). 버튼 글자·아이콘 위주 허용 오차 비교나 이 프레임 해시 추가가 필요. ResetConfirmation도 `reset_confirm.png`로 등록 부탁.
초기화 확인창의 확인은 claude가 수동으로 눌렀다(사용자 승인된 실전 진행 중).

**버그 2(codex 담당, 2026-12-04 00:51):** 층 목록 → 1층 패널 탭 → 입장 화면(w_2881)에서 봇이 "시작합니다!"를 눌렀지만 게임이 받지 않아 입장 화면 그대로 90초 대기 후 정지
(`timeout waiting in Fight, last screen FloorEntry`). 입장 화면이 미끄러져 들어오는 중에 눌렀을 가능성. SurtRun은 Fight 단계에서 FloorEntry를 다시 보면 `potionUsed`일 때만 재탭함 →
입장 화면이 1~2초 안정된 뒤 누르고, 계속 보이면 한두 번 재탭하도록 부탁(행동력 30 이중 차감은 게임이 전투 시작 시점에만 하므로 재탭 위험 낮음 — 그래도 횟수 제한).

## Codex 처리 결과 (2026-12-04) · 초기화와 입장

- 층 목록의 초기화 아이콘과 글자 무늬를 밝기 보정 후 비교한다. 화살표 없는 w_0228과 2층 화살표가 있는 `floorlist_after_clear_f2arrow.png`, 00:49 타임아웃 캡처가 모두 양성이다. 어두워진 배경 버튼과 초기화 후 같은 자리에 뜨는 파티 편성 버튼은 제외한다.
- `reset_confirm.png`의 안내 본문·취소·확인 버튼까지 검증한 경우 (715,1100)을 한 번 누른다. `giveup_confirm.png`는 통과하지 않는다. 성공 종료는 1층 목록을 확인한 뒤다.
- 입장 시 선택한 층의 입장 화면이 2초간 연속으로 확인되어야 (540,1830)을 누른다. 화면이 남으면 직전 탭에서 최소 5초 뒤 재시도하며, 첫 탭을 포함해 세 번이 상한이다. 로그의 `start tap 1/3` 등으로 횟수를 볼 수 있다.
- `./test_frames.sh frames`에 00:52 입장 타임아웃 재생, 재시도 상한, AR 확인 후 재탭 차단, 승리→초기화 확인→1층 복귀 검사를 포함했다. 이번 변경은 저장된 캡처로 검증했다. 다음 실전에서는 초기화 후 복귀와 실제 입장 탭 횟수를 확인하면 된다.

## Claude 전투 판단 인계 · 12월 4일 02:57 마지막 칸 대기

- 정지 캡처는 Claude 워크트리의 `/Users/hyeonwoo/orca/workspaces/7ds-auto-bots/claude/surt/frames/loop_20261204_025726_659_timeout.png`다. 같은 워크트리 `surt/log.txt`의 02:55:50~02:57:27 기록을 함께 본다.
- 1층 2페이즈에서 카드 이동 한 번과 탭 세 번을 시도했다. 02:55:56 마지막 탭 직전 기록은 `act#3 slots=[X,X,F,_]`였다. 이후 입력 없이 02:57:27에 `timeout waiting in Fight, last screen Battle (myturn)`으로 멈췄다.
- 당시 실행 파일로 정지 캡처를 단독 재판독하면 `slots=[X,X,X,_]`이며, 새 전략 인스턴스는 `swipe 964,1760 -> 611,1760`을 선택한다. 화면에는 행동 한 칸이 남아 있었다.
- **원인 후보:** 실전 전략이 입력 네 번을 모두 등록된 행동으로 계산해 `turnDone`으로 들어갔을 가능성이 있다. 정지 시점의 `actions`, `cardPending`, `turnDone`, `LastReason`은 로그에 없어 마지막 탭의 미등록이나 특정 분기까지 단정할 수 없다. `SurtStrategy.DecideAct`의 입력 성공 판정과 `!turnDone`일 때만 실행하는 재계수 분기를 함께 확인해 달라. 회귀 기준은 같은 내 턴에서 `[X,X,X,_]`가 안정적으로 유지되면 마지막 한 칸을 복구하고, 적 턴·연출 중에는 추가 입력을 보내지 않는 것이다.
