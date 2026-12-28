#!/usr/bin/env python3
"""보스별 실제 획득 보상 집계 / C# 봇의 보존된 결과 화면 분석. ADB 사용 없음."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
BOSSES = ('hraesvelgr', 'eikthyrnir', 'skoll-hati', 'ratatoskr', 'surt')


def drain(folder):
    from PIL import Image
    from pybattle.rewards import record
    for receipt in sorted((folder / 'reward-pending').glob('*.json')):
        meta = json.loads(receipt.read_text(encoding='utf-8-sig'))
        path = receipt.with_suffix('.png')
        with Image.open(path) as image:
            row = record(folder, image.convert('RGB'), **meta)
        print('%s %s층 보상: %s (%s)' % (row['boss'], row['floor'], row['status'], row['screenshot']))
        receipt.unlink()
        path.unlink()


def recheck(folder):
    from PIL import Image
    from pybattle.rewards import read
    path = folder / 'rewards.jsonl'
    if not path.exists(): return
    rows = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
    count = 0
    for row in rows:
        if row.get('part') == 'first_clear': continue  # Separate target-resource popup; keep verified items.
        if row['status'] != 'review' or row['result'] != 'win': continue
        with Image.open(folder / row['screenshot']) as image:
            parsed = read(image.convert('RGB'))
        row.update(parsed)
        count += 1
    temp = path.with_suffix('.jsonl.tmp')
    temp.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows), encoding='utf-8')
    temp.replace(path)
    results_path = folder / 'results.json'
    if results_path.exists():
        results = json.loads(results_path.read_text(encoding='utf-8'))
        statuses = {row['attempt']: row['status'] for row in rows}
        for result in results:
            if result.get('reward_attempt') in statuses:
                result['reward_status'] = statuses[result['reward_attempt']]
        temp_results = results_path.with_suffix('.json.tmp')
        temp_results.write_text(json.dumps(results, ensure_ascii=False, indent=0), encoding='utf-8')
        temp_results.replace(results_path)
    print('확인 필요 기록 %d건 재판독(시도 ID와 획득 시각 유지)' % count)


def load(roots):
    events = {}
    for root in roots:
        for boss in BOSSES:
            paths = [root / boss / 'rewards.jsonl']
            if boss == 'eikthyrnir': paths.append(root / boss / 'farm/rewards.jsonl')
            for path in paths:
                if not path.exists(): continue
                for n, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
                    if not line.strip(): continue
                    try: row = json.loads(line)
                    except ValueError as ex: raise ValueError('%s:%d: %s' % (path, n, ex)) from ex
                    events[(row['boss'], row['attempt'])] = row
    return list(events.values())


def totals(rows):
    counts = Counter()
    for row in rows:
        if row['result'] != 'win': continue
        for item in row['items']:
            if item['id'] and isinstance(item['quantity'], int):
                counts[(row['boss'], row['floor'], item['name'])] += item['quantity']
        if isinstance(row['gold'], int): counts[(row['boss'], row['floor'], '골드')] += row['gold']
    return counts


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('roots', nargs='*', type=Path, default=[ROOT])
    p.add_argument('--drain', type=Path, help='C# 보스 폴더의 보류 화면을 분석')
    p.add_argument('--recheck', type=Path, help='아이콘 참조를 추가한 뒤 확인 필요 기록 재판독(봇 정지 중)')
    p.add_argument('--csv', type=Path, help='집계 CSV 저장')
    args = p.parse_args()
    if args.drain:
        drain(args.drain.resolve()); return
    if args.recheck:
        recheck(args.recheck.resolve()); return
    rows = load(args.roots)
    print('| 보스 | 층 | 아이템 | 실제 획득 합계 |')
    print('|---|---:|---|---:|')
    values = sorted(totals(rows).items())
    for (boss, floor, name), qty in values: print('| %s | %d | %s | %s |' % (boss, floor, name, format(qty, ',')))
    if args.csv:
        with args.csv.open('w', encoding='utf-8-sig', newline='') as f:
            writer = csv.writer(f); writer.writerow(['보스', '층', '아이템', '실제 획득 합계'])
            for key, qty in values: writer.writerow([*key, qty])
    review = [r for r in rows if r['status'] == 'review']
    print('\n보상 기록 %d건, 확인 필요 %d건. 판독된 항목만 합산하며 재고·소비량은 별도입니다.' % (len(rows), len(review)))
    for r in review: print('확인 필요: %s %s %s' % (r['boss'], r['t'], r['screenshot']))
    pending = sum(len(list((root / boss / 'reward-pending').glob('*.json'))) for root in args.roots for boss in BOSSES)
    if pending: print('분석 대기 %d건: --drain 보스폴더 로 재처리하세요.' % pending)

if __name__ == '__main__': main()
