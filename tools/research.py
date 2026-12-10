"""Reproducible, standard-library analysis of the frozen public round snapshots."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[1]
OUTCOMES = ('Leaf', 'BatteryCharger', 'MonsterMash', 'Fireball', 'HotSpot', 'StormBonus')


def utc(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat()


def wilson(hits, total):
    if not total:
        return [None, None]
    z = 1.959963984540054
    p = hits / total
    divisor = 1 + z*z/total
    middle = (p + z*z/(2*total)) / divisor
    half = z * math.sqrt(p*(1-p)/total + z*z/(4*total*total)) / divisor
    return [middle-half, middle+half]


def distribution(values):
    values = sorted(values)
    if not values:
        return {'n': 0}
    def percentile(p):
        return values[max(0, math.ceil(p*len(values))-1)]
    return {'n': len(values), 'mean': statistics.fmean(values), 'min': values[0],
            'median': percentile(.5), 'p90': percentile(.9), 'p99': percentile(.99), 'max': values[-1]}


def normalize_mirror(document):
    fields = document['fields']
    required = {'settled_at', 'outcome', 'number', 'payout', 'boost', 'bonus'}
    if not required.issubset(fields):
        raise ValueError('Missing mirror fields')
    rounds = {}
    duplicates = 0
    for values in document['rounds']:
        if len(values) != len(fields):
            raise ValueError('Unexpected row length')
        row = dict(zip(fields, values))
        if row['outcome'] not in OUTCOMES or not isinstance(row['settled_at'], int):
            raise ValueError('Invalid outcome or settlement time')
        number = row['number']
        if row['outcome'] != 'Leaf' and (number is None or str(number) not in map(str, range(1, 21))):
            raise ValueError('Invalid numbered outcome')
        # The mirror has no official round ID. This proxy applies only to its single table.
        key = row['settled_at']
        if key in rounds:
            if row != rounds[key]:
                raise ValueError(f'Conflicting rows at {key}')
            duplicates += 1
        else:
            rounds[key] = row
    return sorted(rounds.values(), key=lambda r: r['settled_at']), duplicates


def analyze(document, upstream=()):
    rows, duplicates = normalize_mirror(document)
    if not rows:
        raise ValueError('No settled rounds')
    by_outcome = {name: [r for r in rows if r['outcome'] == name] for name in OUTCOMES}
    boundary = datetime.fromtimestamp(rows[int(len(rows)*.8)]['settled_at'], timezone.utc)
    split = int(boundary.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    train = [r for r in rows if r['settled_at'] < split]
    validation = [r for r in rows if r['settled_at'] >= split]
    gaps = [b['settled_at']-a['settled_at'] for a, b in zip(rows, rows[1:])]
    frequencies = {}
    for outcome, group in by_outcome.items():
        frequencies[outcome] = {'n': len(group), 'share': len(group)/len(rows),
            'wilson95': wilson(len(group), len(rows)),
            'train_share': sum(r['outcome'] == outcome for r in train)/len(train) if train else None,
            'validation_share': sum(r['outcome'] == outcome for r in validation)/len(validation) if validation else None,
            'round_maximum': distribution(r['payout'] for r in group if r['payout'] is not None)}
    storm = [r for r in by_outcome['StormBonus'] if r['bonus'] and len(r['bonus'].get('o', [])) == 3]
    hot = [r for r in by_outcome['HotSpot'] if r['bonus']]
    storm_mean = [statistics.fmean(o[1] for o in r['bonus']['o']) for r in storm]
    storm_max = [max(o[1] for o in r['bonus']['o']) for r in storm]
    upstream_unique = {}
    for event in upstream:
        if event['id'] in upstream_unique and upstream_unique[event['id']] != event:
            raise ValueError('Conflicting upstream round ID')
        upstream_unique[event['id']] = event
    upstream_counts = Counter()
    bonus_fields = defaultdict(Counter)
    formulas = Counter()
    matches = 0
    mirror_keys = {(r['settled_at'], r['outcome'], str(r['number'])) for r in rows}
    for event in upstream_unique.values():
        data = event['data']
        wheel = data['result']['wheelResult']
        sector = wheel['wheelSector']
        outcome = 'Leaf' if sector['type'] == 'EvoLeaf' or sector.get('outcome') == 'EvoLeaf' else sector.get('outcome')
        upstream_counts[outcome] += 1
        settled = int(datetime.fromisoformat(data['settledAt'].replace('Z', '+00:00')).timestamp())
        number = str(sector['type']) if outcome != 'Leaf' else 'None'
        matches += (settled, outcome, number) in mirror_keys
        bonus = wheel.get('bonusRound', {})
        bonus_fields[outcome].update(bonus.keys())
        boost = wheel.get('multiplier', 1)
        maximum = wheel['maxMultiplier']
        if outcome == 'MonsterMash':
            reels = [bonus.get(k) for k in ('topReel', 'middleReel', 'bottomReel')]
            if all(reels):
                regular = sum(x['multiplier'] for x in reels if x['multiplierType'] == 'Regular')
                global_ = math.prod(x['multiplier'] for x in reels if x['multiplierType'] == 'Global')
                formulas['monster_checked'] += 1
                formulas['monster_matches'] += min(regular*global_*boost, 10000) == maximum
                formulas['monster_special_present'] += any(x['multiplierType'] == 'Special' for x in reels)
        elif outcome == 'StormBonus':
            for offer in bonus.get('offers', []):
                formulas['storm_offers_checked'] += 1
                value = offer['initialMultiplier']*offer.get('extraMultiplier', 1)*boost
                formulas['storm_offers_matches'] += min(value, 20000) == offer['bonusMultiplier']
        elif outcome == 'Fireball' and bonus.get('ballDrops'):
            multiplier = bonus['ballDrops'][-1].get('landingSegment', {}).get('multiplier', {})
            if multiplier.get('type') == 'Regular':
                formulas['fireball_checked'] += 1
                formulas['fireball_final_matches'] += min(float(multiplier['value']), 10000) == maximum
        elif outcome == 'BatteryCharger':
            green = [x for x in bonus.get('batteries', []) if
                     x.get('multiplier', {}).get('type') == 'Regular' and x.get('wheelResult', {}).get('charged')]
            if len(green) == 1:
                formulas['battery_green_checked'] += 1
                formulas['battery_green_matches'] += min(green[0]['multiplier']['finalValue'], 10000) == maximum
    candidates = {'approved_for_generation': False, 'fit_scope': 'training dates only; observed winning segment, not all 20 assignments',
        'wheel_counts': {'Leaf': 19, 'numbered': 20},
        'conditional_bonus_weights': dict(Counter(r['outcome'] for r in train if r['outcome'] != 'Leaf')),
        'winning_boost_weights_by_bonus': {name: dict(Counter(str(r['boost'] or 1) for r in train if r['outcome'] == name))
                                           for name in OUTCOMES if name != 'Leaf'},
        'unidentified': ['hotspot_base_board_and_offset_mapping', 'storm_regular_hit_subsets',
                         'full_wheel_bonus_assignment_joint_distribution', 'monster_special_payload_decoding']}
    return {'rounds': len(rows), 'duplicates_removed': duplicates,
        'dedup_key': 'single table + integer settled_at proxy (mirror lacks round IDs)',
        'start_utc': utc(rows[0]['settled_at']), 'end_utc': utc(rows[-1]['settled_at']),
        'median_gap_seconds': statistics.median(gaps) if gaps else None,
        'maximum_gap_seconds': max(gaps, default=0), 'gaps_over_300_seconds': sum(g > 300 for g in gaps),
        'split_utc': utc(split), 'train_rounds': len(train), 'validation_rounds': len(validation),
        'frequencies': frequencies,
        'winning_segment_boost_counts': dict(Counter(str(r['boost'] or 1) for r in rows)),
        'hotspot': {'rounds_with_bonus': len(hot), 'grid_offset_present': sum(bool(r['bonus'].get('g')) for r in hot),
            'double_offset_present': sum(bool(r['bonus'].get('d')) for r in hot), 'full_boards_present': 0},
        'storm': {'complete_three_offers': len(storm), 'uniform_choice_round_mean': distribution(storm_mean),
            'round_maximum_mean': statistics.fmean(storm_max) if storm_max else None,
            'maximum_selection_bias_ratio': statistics.fmean(storm_max)/statistics.fmean(storm_mean) if storm_mean else None},
        'formula_audit': dict(formulas), 'model_candidates': candidates,
        'upstream': {'unique_rounds': len(upstream_unique), 'duplicate_rows': len(upstream)-len(upstream_unique), 'matched_mirror_rounds': matches,
            'outcome_counts': dict(upstream_counts), 'bonus_fields': {k: dict(v) for k, v in bonus_fields.items()}}}


def markdown(metrics):
    m = metrics
    lines = ['# Lightning Storm 歷史回合研究', '',
        f"樣本：**{m['rounds']:,} 個去重回合**，UTC {m['start_utc']} 至 {m['end_utc']}。", '',
        '這是已觀測結果的統計，並非官方內部機率表。尚未採用未識別參數作為遊戲預設模型。', '',
        '## 資料品質與驗證切分', '',
        f"- 移除完全相同重複記錄：{m['duplicates_removed']}；鏡像不含 round ID，使用單一桌台的整秒結算時間作去重代理。",
        f"- 回合間隔中位數 {m['median_gap_seconds']} 秒，最大 {m['maximum_gap_seconds']} 秒；超過 300 秒的間隔 {m['gaps_over_300_seconds']} 處。間隔可能是停台或漏錄，不能宣稱完整涵蓋。",
        f"- UTC {m['split_utc']} 前 {m['train_rounds']} 回合作訓練，之後 {m['validation_rounds']} 回合保留驗證；同局三道不拆為獨立樣本。",
        f"- 上游原始資料 {m['upstream']['unique_rounds']} 個唯一 round ID，其中 {m['upstream']['matched_mirror_rounds']} 個以時間、結果和號碼對應到鏡像；不重複加入統計。", '',
        '## 結果出現率', '',
        'Wilson 95% 區間只表示此樣本的抽樣不確定性，不涵蓋漏錄、來源錯誤或版本偏差。', '',
        '| 結果 | 回合 | 比例 | 95% 區間 | 訓練比例 | 保留驗證比例 |',
        '| --- | ---: | ---: | --- | ---: | ---: |']
    for name, f in m['frequencies'].items():
        lo, hi = f['wilson95']
        train = f"{f['train_share']:.2%}" if f['train_share'] is not None else '—'
        valid = f"{f['validation_share']:.2%}" if f['validation_share'] is not None else '—'
        lines.append(f"| {name} | {f['n']} | {f['share']:.2%} | {lo:.2%}–{hi:.2%} | {train} | {valid} |")
    hs, storm = m['hotspot'], m['storm']
    audit = m['formula_audit']
    lines += ['', '## 公式交叉核對與候選模型', '',
        '| 可核對的欄位算式 | 匹配 / 可核對樣本 |', '| --- | ---: |',
        f"| Monster 已解碼 Regular 總和 × Global 乘積 × 輪盤 boost，上限 10,000 | {audit.get('monster_matches', 0)} / {audit.get('monster_checked', 0)} |",
        f"| Storm initial × extra（缺省 1）× 輪盤 boost，上限 20,000 | {audit.get('storm_offers_matches', 0)} / {audit.get('storm_offers_checked', 0)} 道 |",
        f"| Fireball 最後 Regular 的 value 已是最終值，不能再乘 boost | {audit.get('fireball_final_matches', 0)} / {audit.get('fireball_checked', 0)} |",
        f"| Battery 唯一綠色 Regular 的 finalValue | {audit.get('battery_green_matches', 0)} / {audit.get('battery_green_checked', 0)} |", '',
        f"Monster 有 {audit.get('monster_special_present', 0)} 回合帶 Special 類型；其已解碼 Regular 值能重現最終結果，但 Special 自身如何改變原始捲軸值仍未識別。以上是資料表示的核對，不是各中間事件的完整反推。", '',
        '候選模型採訓練日期的 Bonus 條件次數與每類 boost 聯合次數作權重；輪盤維持公開的 19/39 Leaf。參數保存在 `data/model_candidates.json`，**approved_for_generation=false**。沒有把驗證日期拿來擬合，也沒有默認各種 Bonus 與 boost 獨立。']
    lines += ['', '## Hot Spot 與 Storm 的可識別範圍', '',
        f"- Hot Spot：{hs['rounds_with_bonus']} 回合有 Bonus 摘要，{hs['grid_offset_present']} 回合有 grid offset，{hs['double_offset_present']} 回合有 double offset；沒有 108 格陣列。無法直接算全盤均值、重建母盤或確定 offset 對九格的映射。",
        f"- Storm：{storm['complete_three_offers']} 回合有三道起始與最終結果。可以估計三道的聯合結果，但沒有命中的 Regular 清單，不能由總和唯一還原組成。",
        f"- Storm 每局最高值的平均為 {storm['round_maximum_mean']:.4f}x；同局三道等機率選擇的平均為 {storm['uniform_choice_round_mean']['mean']:.4f}x。以前者代替隨機選擇的結果會高估約 {storm['maximum_selection_bias_ratio']:.3f} 倍。此比較是 Bonus 內部的條件平均，**不是玩家 RTP**。", '',
        '## 建模結論與待審閱選擇', '',
        '1. 輪盤依公開的 19 Leaf + 20 編號格建模；禁止下注 Leaf 不改變輪盤機率。',
        '2. 可觀測的 Bonus 類型、獲勝格 boost 與 Bonus 外顯結果，可提出經保留資料驗證的經驗分布。尚不能反推其餘未開出號碼的完整分配。',
        '3. Hot Spot 母盤、Storm 命中聯合權重及未記錄中間事件仍不可識別。應先補來源／回放證據，或經使用者同意後採明確標記的近似。',
        '4. 5,600 級樣本符合 5k 起點；50k 免費歷史回填尚未證實。CasinoScores 少量測試約只提供 72 小時；TrackerSino 需 key，未購買或登入。',
        '5. 公開規則的加乘順序可以做獨立規則引擎與固定案例；**未經審閱，不啟用自動隨機 Bonus 生成模型**。',
        '6. Bonus 派彩暫以有效下注 × 最終倍率解讀，不另加一次本金；公開 PDF 未明文說明本金另退，需有下注前後餘額的結算樣本確認。此項在核心中明確固定並以測試記錄，避免混淆派彩與淨利。', '',
        '## 重現與來源', '',
        '- 分析：`py -3.13 tools/research.py`（不連網，使用已凍結快照）。',
        '- 更新快照：`powershell -File tools/fetch_data.ps1 -Refresh`；會改變研究輸入，需重新分析及審閱。',
        '- [CasinoDrop](https://casinodrop.com/tracker/lightningstorm/)；鏡像資料按其聲明採 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，來源歸屬 CasinoDrop / 上游 CasinoScores。',
        '- [CasinoScores](https://www.casino.org/casinoscores/lightning-storm/)、[Evolution 規則](https://games.evolution.com/live-casino/game-shows/lightning-storm/)。',
        '- `data/raw/manifest.json` 保存下載時間、來源 URL 及 SHA-256；`data/research_metrics.json` 保存完整統計，包括最高值分位數，這些不是玩家 RTP。', '']
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw', type=Path, default=ROOT/'data/raw')
    args = parser.parse_args()
    manifest = json.loads((args.raw/'manifest.json').read_text(encoding='utf-8-sig'))
    for entry in manifest['sources']:
        payload = (args.raw/entry['path']).read_bytes()
        if hashlib.sha256(payload).hexdigest() != entry['sha256']:
            raise ValueError(f"Snapshot checksum mismatch: {entry['path']}")
    mirror = json.loads((args.raw/'casinodrop-history.json').read_text(encoding='utf-8-sig'))
    upstream = []
    for entry in manifest['sources']:
        if entry['path'].startswith('casinoscores-'):
            upstream.extend(json.loads((args.raw/entry['path']).read_text(encoding='utf-8-sig')))
    metrics = analyze(mirror, upstream)
    if metrics['rounds'] < 5000:
        raise ValueError('Research minimum of 5,000 unique rounds not met')
    (ROOT/'data/research_metrics.json').write_text(json.dumps(metrics, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    (ROOT/'data/model_candidates.json').write_text(json.dumps(metrics['model_candidates'], ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    (ROOT/'docs').mkdir(exist_ok=True)
    (ROOT/'docs/RESEARCH.md').write_text(markdown(metrics), encoding='utf-8')
    print(f"Analyzed {metrics['rounds']} rounds; upstream {metrics['upstream']['unique_rounds']}; report docs/RESEARCH.md")


if __name__ == '__main__':
    main()
