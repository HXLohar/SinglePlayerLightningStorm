"""Reproducible, standard-library analysis of the frozen public round snapshots."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
from random import Random
import statistics

ROOT = Path(__file__).resolve().parents[1]
OUTCOMES = ('Leaf', 'BatteryCharger', 'MonsterMash', 'Fireball', 'HotSpot', 'StormBonus')
FIXED_SYMBOL_COUNTS = dict(zip(OUTCOMES, (19, 6, 5, 4, 4, 1)))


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


def mean_estimate(samples):
    samples = tuple(samples)
    if not samples:
        return {'n': 0, 'ev': None, 'bootstrap95': None}
    rng = Random(20261210)
    means = sorted(statistics.fmean(rng.choices(samples, k=len(samples))) for _ in range(1000))
    return {'n': len(samples), 'ev': statistics.fmean(samples),
            'bootstrap95': [means[24], means[974]], 'resampling_unit': 'round'}


def bonus_evs(rows):
    """Conditional payout EV per effective unit, retaining internal bonus multipliers.

    Primary estimates use actual no-wheel-boost rounds. Counterfactual deboosting
    uses only non-capped outcomes and assumes the same underlying bonus path.
    """
    result = {}
    for name in OUTCOMES[1:]:
        group = [r for r in rows if r['outcome'] == name]
        plain = [r for r in group if not r['boost']]
        if name == 'HotSpot':
            def bounds(sample, normalize):
                complete = [r for r in sample if r['bonus'] and r['bonus'].get('min') is not None and r['bonus'].get('max') is not None]
                uncapped = [r for r in complete if not normalize or r['bonus']['max'] < 10000]
                return {'n': len(uncapped), 'ev': None,
                        'lower': statistics.fmean(r['bonus']['min']/(r['boost'] or 1 if normalize else 1) for r in uncapped) if uncapped else None,
                        'upper': statistics.fmean(r['bonus']['max']/(r['boost'] or 1 if normalize else 1) for r in uncapped) if uncapped else None,
                        'reason': 'No 108-cell board; these are bounds, not an EV estimate or a confidence interval',
                        'capped_or_incomplete_excluded': len(sample)-len(uncapped)}
            result[name] = {'no_wheel_boost': bounds(plain, False), 'deboosted_same_path': bounds(group, True)}
        elif name == 'StormBonus':
            def estimates(sample, normalize):
                complete = [r for r in sample if r['bonus'] and len(r['bonus'].get('o', [])) == 3]
                eligible = [r for r in complete if not normalize or max(o[1] for o in r['bonus']['o']) < 20000]
                options = [[o[1]/(r['boost'] or 1 if normalize else 1) for o in r['bonus']['o']] for r in eligible]
                estimate = mean_estimate(statistics.fmean(offers) for offers in options)
                estimate['strike_evs'] = [statistics.fmean(o[i] for o in options) for i in range(3)] if options else []
                estimate['choice_policy'] = 'uniform preselection of one of three strikes; resample whole rounds'
                estimate['capped_or_incomplete_excluded'] = len(sample)-len(eligible)
                return estimate
            result[name] = {'no_wheel_boost': estimates(plain, False), 'deboosted_same_path': estimates(group, True)}
        else:
            cap = 10000
            eligible = [r for r in group if r['payout'] < cap]
            result[name] = {'no_wheel_boost': mean_estimate(r['payout'] for r in plain),
                            'deboosted_same_path': {**mean_estimate(r['payout']/(r['boost'] or 1) for r in eligible),
                                                   'capped_excluded': len(group)-len(eligible)}}
    return result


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
        boost = row['boost'] or 1
        if not isinstance(boost, (int, float)) or isinstance(boost, bool) or not math.isfinite(boost) or boost != int(boost) or not 1 <= boost <= 50:
            raise ValueError('Invalid wheel boost')
        if row['outcome'] == 'Leaf' and boost != 1:
            raise ValueError('Leaf cannot carry a boost')
        row['boost'] = int(boost) if boost > 1 else None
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
            'fixed_model_probability': FIXED_SYMBOL_COUNTS[outcome]/39,
            'wilson95': wilson(len(group), len(rows)),
            'train_share': sum(r['outcome'] == outcome for r in train)/len(train) if train else None,
            'validation_share': sum(r['outcome'] == outcome for r in validation)/len(validation) if validation else None,
            'round_maximum': distribution(r['payout'] for r in group if r['payout'] is not None)}
    storm = [r for r in by_outcome['StormBonus'] if r['bonus'] and len(r['bonus'].get('o', [])) == 3]
    hot = [r for r in by_outcome['HotSpot'] if r['bonus']]
    storm_mean = [statistics.fmean(o[1] for o in r['bonus']['o']) for r in storm]
    storm_max = [max(o[1] for o in r['bonus']['o']) for r in storm]
    numbered = sum(r['outcome'] != 'Leaf' for r in rows)
    boosted_counts = Counter(r['boost'] for r in rows if r['boost'])
    boosted_n = sum(boosted_counts.values())
    mean_count_interval = [v*20 if v is not None else None for v in wilson(boosted_n, numbered)]
    boost_analysis = {
        'boosted_winning_rounds': boosted_n, 'numbered_rounds': numbered,
        'winning_boost_value_distribution': [
            {'multiplier': value, 'n': count, 'share_of_observed_boosts': count/boosted_n,
             'wilson95': wilson(count, boosted_n)} for value, count in sorted(boosted_counts.items())],
        'full_wheel_boost_count_distribution': None,
        'count_values_requested_for_investigation': [2, 3, 4, 5],
        'estimated_mean_boosted_spots': 20*boosted_n/numbered if numbered else None,
        'estimated_mean_boosted_spots_wilson95': mean_count_interval,
        'assumption': 'uniform numbered landing independent of pre-spin boosts; winning-spot records only',
        'identifiability': 'mean K is estimable; P(K=2),P(K=3),P(K=4),P(K=5) are not identifiable from these records'}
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
        'symbol_count_policy': 'user-selected fixed multiplicities; uniform symbol shuffle and physical sector sampling',
        'wheel_counts': FIXED_SYMBOL_COUNTS,
        'observed_training_bonus_counts_not_generation_weights': dict(Counter(r['outcome'] for r in train if r['outcome'] != 'Leaf')),
        'boost_count_distribution': None,
        'winning_boost_weights_by_bonus': {name: dict(Counter(str(r['boost'] or 1) for r in train if r['outcome'] == name))
                                           for name in OUTCOMES if name != 'Leaf'},
        'unidentified': ['hotspot_base_board_and_offset_mapping', 'storm_regular_hit_subsets',
                         'boost_count_and_symbol_placement_joint_distribution', 'monster_special_payload_decoding']}
    return {'rounds': len(rows), 'duplicates_removed': duplicates,
        'dedup_key': 'single table + integer settled_at proxy (mirror lacks round IDs)',
        'start_utc': utc(rows[0]['settled_at']), 'end_utc': utc(rows[-1]['settled_at']),
        'median_gap_seconds': statistics.median(gaps) if gaps else None,
        'maximum_gap_seconds': max(gaps, default=0), 'gaps_over_300_seconds': sum(g > 300 for g in gaps),
        'split_utc': utc(split), 'train_rounds': len(train), 'validation_rounds': len(validation),
        'frequencies': frequencies,
        'boost_analysis': boost_analysis,
        'bonus_evs_without_wheel_boost': bonus_evs(rows),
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
        '| 結果 | 固定模型機率 | 回合 | 實測比例 | 95% 區間 | 訓練比例 | 保留驗證比例 |',
        '| --- | ---: | ---: | ---: | --- | ---: | ---: |']
    for name, f in m['frequencies'].items():
        lo, hi = f['wilson95']
        train = f"{f['train_share']:.2%}" if f['train_share'] is not None else '—'
        valid = f"{f['validation_share']:.2%}" if f['validation_share'] is not None else '—'
        lines.append(f"| {name} | {FIXED_SYMBOL_COUNTS[name]}/39 = {f['fixed_model_probability']:.2%} | {f['n']} | {f['share']:.2%} | {lo:.2%}–{hi:.2%} | {train} | {valid} |")
    boost = m['boost_analysis']
    lines += ['', '## 固定符號與輪盤 boost', '',
        '使用者選定符號按輪盤存在數量抽樣：Leaf 19、Battery 6、Monster 5、Fireball 4、Hot Spot 4、Storm 1。Storm 固定 1/39，不以這批實測比例重新擬合。編號格符號每輪打散，保留固定數量。[CasinoScores 配置說明](https://www.casino.org/casinoscores/es/lightning-storm/predictions/)。', '',
        f"以下是 **{boost['boosted_winning_rounds']} 個開中 boost 的回合**，不是每輪全部 boost 的盤點。", '',
        '| 獲勝號碼的 boost | 次數 | 占觀測到的 boost |', '| --- | ---: | ---: |']
    for row in boost['winning_boost_value_distribution']:
        lines.append(f"| x{row['multiplier']} | {row['n']} | {row['share_of_observed_boosts']:.2%} |")
    mean = boost['estimated_mean_boosted_spots']
    lo, hi = boost['estimated_mean_boosted_spots_wilson95']
    lines += ['',
        f"在編號格等機率開出且獨立於先前 boost 分配的假設下，可估計 E[K] = 20 × {boost['boosted_winning_rounds']} / {boost['numbered_rounds']} = **{mean:.4f} 個/輪**，轉換後的 Wilson 95% 區間約 {lo:.3f}–{hi:.3f}。這不是 2、3、4、5 個的分布。",
        '現有來源不含每輪 20 個號碼的 boost 配置，故 P(K=2)、P(K=3)、P(K=4)、P(K=5) 保持未知。2–5 是待核實的支持範圍；未觀測到的倍率值不能因此設為不可能。倍率表可作已觀測 boosted slot 的樣本分布，但還不能證明其與符號、K 或其他位置獨立。']
    evs = m['bonus_evs_without_wheel_boost']
    lines += ['', '## 各 Bonus 的無輪盤 boost EV', '',
        'EV 指「已觸發該 Bonus，對每 1 單位有效注額的平均派彩倍率」，不是整體 RTP 或每輪投注淨 EV。只去除輪盤 boost；Bonus 內部 Global、Double 與 Hot Spot 九格 ×2 保留。主估計直接使用實際沒有輪盤 boost 的回合。Storm 假設事前等機率選三道之一；Hot Spot 假設事前等機率選 108 格，但缺盤面所以只能給界限。', '',
        '| Bonus | 無 boost 回合 | 派彩 EV | 按回合 bootstrap 95% 區間 | 同路徑去 boost EV（補充） |',
        '| --- | ---: | ---: | --- | ---: |']
    for name, item in evs.items():
        plain, normalized = item['no_wheel_boost'], item['deboosted_same_path']
        if name == 'HotSpot':
            lines.append(f"| {name} | {plain['n']} | 無法識別 | 均值界限 {plain['lower']:.4f}–{plain['upper']:.4f}x，非信賴區間 | 無法識別 |")
        else:
            lo, hi = plain['bootstrap95']
            lines.append(f"| {name} | {plain['n']} | {plain['ev']:.4f}x | {lo:.4f}–{hi:.4f}x | {normalized['ev']:.4f}x（n={normalized['n']}） |")
    strike_evs = evs['StormBonus']['no_wheel_boost']['strike_evs']
    lines += ['',
        'Storm 各固定選項 EV：'+ '、'.join(f"第 {i+1} 道 {v:.4f}x" for i, v in enumerate(strike_evs))+'。',
        '補充欄將未封頂的最終值除以輪盤 boost，假設去除 boost 後仍走同一路徑；不能證明官方生成權重與 boost 無關，因此不取代無 boost 子樣本。封頂結果不能直接反除，已從補充估計排除。',
        'Bootstrap 以完整回合重抽 1,000 次，固定種子重現結果，沒有把 Storm 三道當成三倍獨立樣本。區間只反映這批樣本，不能涵蓋未觀測到的稀有大獎或資料漏錄；EV 描述性統計使用全部無 boost 回合，不回填候選模型的訓練權重。']
    hs, storm = m['hotspot'], m['storm']
    audit = m['formula_audit']
    lines += ['', '## 公式交叉核對與候選模型', '',
        '| 可核對的欄位算式 | 匹配 / 可核對樣本 |', '| --- | ---: |',
        f"| Monster 已解碼 Regular 總和 × Global 乘積 × 輪盤 boost，上限 10,000 | {audit.get('monster_matches', 0)} / {audit.get('monster_checked', 0)} |",
        f"| Storm initial × extra（缺省 1）× 輪盤 boost，上限 20,000 | {audit.get('storm_offers_matches', 0)} / {audit.get('storm_offers_checked', 0)} 道 |",
        f"| Fireball 最後 Regular 的 value 已是最終值，不能再乘 boost | {audit.get('fireball_final_matches', 0)} / {audit.get('fireball_checked', 0)} |",
        f"| Battery 唯一綠色 Regular 的 finalValue | {audit.get('battery_green_matches', 0)} / {audit.get('battery_green_checked', 0)} |", '',
        f"Monster 有 {audit.get('monster_special_present', 0)} 回合帶 Special 類型；其已解碼 Regular 值能重現最終結果，但 Special 自身如何改變原始捲軸值仍未識別。以上是資料表示的核對，不是各中間事件的完整反推。", '',
        '原始研究候選保存在 `data/model_candidates.json`：符號使用固定數量，實測 Bonus 次數只作診斷；每類 boost 的候選權重只取訓練日期的獲勝號碼觀測。整輪 boost 個數分布仍是 null，**approved_for_generation=false**，代表來源不足以直接識別完整模型。使用者後續允許自擬近似；獨立的生成模型與假設見 [MODEL_VALIDATION.md](MODEL_VALIDATION.md) 及 `data/approximate_model.json`，不把近似參數回填成已觀測事實。']
    lines += ['', '## Hot Spot 與 Storm 的可識別範圍', '',
        f"- Hot Spot：{hs['rounds_with_bonus']} 回合有 Bonus 摘要，{hs['grid_offset_present']} 回合有 grid offset，{hs['double_offset_present']} 回合有 double offset；沒有 108 格陣列。無法直接算全盤均值、重建母盤或確定 offset 對九格的映射。",
        f"- Storm：{storm['complete_three_offers']} 回合有三道起始與最終結果。可以估計三道的聯合結果，但沒有命中的 Regular 清單，不能由總和唯一還原組成。",
        f"- Storm 每局最高值的平均為 {storm['round_maximum_mean']:.4f}x；同局三道等機率選擇的平均為 {storm['uniform_choice_round_mean']['mean']:.4f}x。以前者代替隨機選擇的結果會高估約 {storm['maximum_selection_bias_ratio']:.3f} 倍。此比較是 Bonus 內部的條件平均，**不是玩家 RTP**。", '',
        '## 建模結論與待審閱選擇', '',
        '1. 輪盤依公開的 19 Leaf + 20 編號格建模；禁止下注 Leaf 不改變輪盤機率。',
        '2. 符號採固定數量抽樣；獲勝格 boost 與 Bonus 外顯結果可提出經保留資料驗證的經驗分布。其餘未開出號碼的 boost 個數與倍率配置尚未取得。',
        '3. Hot Spot 母盤、Storm 命中聯合權重及未記錄中間事件仍不可識別。應先補來源／回放證據，或經使用者同意後採明確標記的近似。',
        '4. 5,600 級樣本符合 5k 起點；50k 免費歷史回填尚未證實。CasinoScores 少量測試約只提供 72 小時；TrackerSino 需 key，未購買或登入。',
        '5. 公開規則的加乘順序已有獨立規則引擎與固定案例。使用者後續提供影片／圖片並授權自擬近似演算法；生成結果明確標記 approximate，校準與保留日期驗證另列於模型報告。',
        '6. 使用者已確認 Bonus 派彩為有效下注 × 最終倍率，不另退本金；例如功能注額 100 分、30×，只派 3,000 分。核心與測試採此結算。', '',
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
