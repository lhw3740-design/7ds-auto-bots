#!/usr/bin/env python3
"""저장된 초월 4층 결과 집계. 게임/ADB를 사용하지 않는다."""
import argparse
import json
from collections import Counter
from pathlib import Path

BOSSES = {"skoll-hati": "스콜과 하티", "hraesvelgr": "흐레스벨그", "eikthyrnir": "에이크쉬르니르"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", nargs="*", type=Path, default=[Path(__file__).resolve().parents[1]], help="결과를 읽을 저장소 루트(여러 worktree 가능)")
    parser.add_argument("--recent", type=int, default=3)
    args = parser.parse_args()
    if args.recent < 1:
        parser.error("--recent는 1 이상이어야 합니다")
    print("| 보스 | 누적 승/시도 | 성공률 | 패배/포기/정지 | 최근 %d회 | 마지막 결과 |" % args.recent)
    print("|---|---:|---:|---:|---:|---|")
    for folder, name in BOSSES.items():
        records = set()
        for root in args.roots:
            path = root / folder / "results.json"
            if path.exists():
                for row in json.loads(path.read_text()):
                    if row["r"] not in {"win", "lose", "giveup", "stuck"}:
                        raise ValueError("알 수 없는 결과: %s: %r" % (path, row))
                    records.add((row["t"], row["r"]))
        rows = sorted(records)
        counts = Counter(r for _, r in rows)
        recent = rows[-args.recent:]
        if not rows:
            print("| %s | 0/0 | — | — | — | — |" % name)
            continue
        wins = sum(r == "win" for _, r in recent)
        print("| %s | %d/%d | %.1f%% | %d/%d/%d | %d/%d (%.1f%%) | %s |" % (
            name, counts["win"], len(rows), 100 * counts["win"] / len(rows),
            counts["lose"], counts["giveup"], counts["stuck"], wins, len(recent),
            100 * wins / len(recent), rows[-1][0]))
    print("\n성공률 = 승리 / 기록된 전체 시도. 포기·정지도 실패에 포함. 동일 시각·결과의 복사 기록은 중복 제외.")
    print("누적은 개발 중 여러 버전이 섞인 결과이며, 최근 결과는 표본이 적습니다. 입장 실패 등 결과 미기록 시도는 제외됩니다.")


if __name__ == "__main__":
    main()
