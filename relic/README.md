# 성물 강화

게임에서 시작할 영웅의 **상세 화면**을 열고 실행한다. 현재 영웅부터 오른쪽 화살표 순서로 진행하며, 최대 강화·재료 부족·미개방은 건너뛴다. 일반·고대 성물의 정보 화면을 각각 선택해 소유한 성물의 열린 강화 항목만 처리한다. 새 성물 제작이나 장착 변경은 하지 않는다.

루트 기준 명령:

```bash
# 5명 확인만: 재료·골드를 쓰지 않음
bash relic/run.sh scan --max-heroes 5

# 실제 강화: 골드 사용 1억 이하, 1천만 골드 보존
bash relic/run.sh run --max-heroes 300 --gold-budget 100000000 --reserve-gold 10000000

# 실전 1회 강화까지만 검증
bash relic/run.sh run --max-heroes 10 --max-upgrades 1

# 현재 화면만 판독
bash relic/run.sh inspect

# 중지
 touch relic/stop

# 중지 파일을 명시적으로 제거하고 다시 실행
.venv/bin/python -c 'from pathlib import Path; Path("relic/stop").unlink(missing_ok=True)'
```

실행 스크립트는 메인/작업폴더에 이미 설치된 NumPy·Pillow 환경을 찾아 쓴다. 직접 지정하려면 `RELIC_PYTHON=/경로/python bash relic/run.sh run`을 사용한다. macOS Vision OCR용 `swiftc`, Pillow, NumPy가 필요하다. 첫 실행 시 OCR 도구를 `.cache/scene-ocr`로 빌드한다. CLI `--help`에서 처리 횟수/시간 상한을 볼 수 있다.

`relic/events.jsonl`에 영웅·성물·강화 항목별 결과와 원본 화면 경로가 남는다. `upgraded`가 확인된 강화이며, `would_upgrade`는 검사 모드에서 강화 가능하다고 판단한 항목이다. `skip_materials_or_budget`에는 재료 판독과 건너뛴 사유가 남는다. `upgrade_unconfirmed`는 추가 탭 없이 중지한다.


## 제작·강화 현황 보고서

`relic/report.md`와 `relic/report.json`은 확인할 때마다 자동 갱신된다. `report` 명령은 게임 화면을 건드리지 않고 기록을 집계한다.

```bash
bash relic/run.sh report

# 중단 원인을 해결하고 같은 실행의 확인 목록·골드 사용량을 이어감
bash relic/run.sh run --resume --max-heroes 1000 --max-minutes 360
```

보고서는 제작 완료/미제작, 일반/고대, 강화 1·2·3 상태, 공유 영웅, 부족 재료 수량, 확인된 자동 강화 횟수·골드 소비를 표시한다. **성물 기능 없음은 미제작과 구분**한다. 미확인 항목은 추정해 완료로 처리하지 않는다. 탐색 중의 집계는 확인한 범위이며, 목록 순회를 끝내야 전체 현황이다.
