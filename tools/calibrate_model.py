"""Reproduce approximate-model configuration and untouched-date validation offline."""
import argparse
from collections import Counter
import json
from math import sqrt
from statistics import fmean, stdev

from lightning_storm.core import SYMBOL_COUNTS
from lightning_storm.model import ApproximateModel, ROOT, cdf_distance
from tools.research import mean_estimate


def validate(*, samples=10000, wheel_rounds=1000000, seed=20261210):
    model = ApproximateModel(seed=seed)
    results = {}
    for name in SYMBOL_COUNTS:
        if name == 'Leaf':
            continue
        generated, means, doubles, outliers = [], [], Counter(), []
        for _ in range(samples):
            result = model.bonus(name)
            means.append(fmean(result.options))
            generated.extend(result.options)
            if name == 'Fireball':
                doubles[result.metadata['double_count']] += 1
                outliers.append(result.metadata['outlier_count'])
        distribution = {v: n/len(generated) for v,n in Counter(generated).items()}
        entry = {'simulation_rounds': samples, 'model_ev': fmean(means),
                 'model_ev_mc95': [fmean(means)-1.96*stdev(means)/sqrt(samples),
                                   fmean(means)+1.96*stdev(means)/sqrt(samples)],
                 'training_ev_target': model.targets.get(name),
                 'model_payout_distribution': distribution}
        if name == 'HotSpot':
            entry['validation'] = 'No complete historical board; final min/max cannot identify the uniform-choice EV'
        else:
            held = [r for r in model.validation if r['outcome'] == name and not r['boost']]
            values = [o[1] for r in held for o in r['bonus']['o']] if name == 'StormBonus' else [r['payout'] for r in held]
            round_means = [fmean(o[1] for o in r['bonus']['o']) for r in held] if name == 'StormBonus' else values
            entry['holdout'] = mean_estimate(round_means)
            entry['holdout_cdf_distance'] = cdf_distance(distribution, values)
        if doubles:
            entry['generated_double_counts'] = dict(sorted(doubles.items()))
            entry['mean_high_value_pockets_ge_100'] = fmean(outliers)
        results[name] = entry
    counts, boost_counts, boost_values = Counter(), Counter(), Counter()
    returns = {k: [] for k in ('numbers', 'storm_chaser', 'x_chaser', 'full_cover')}
    for _ in range(wheel_rounds):
        wheel, result, assignments = model.draw()
        counts[wheel.bonus or 'Leaf'] += 1
        boost_counts[sum(boost > 1 for _, boost in assignments)] += 1
        if wheel.boost > 1:
            boost_values[wheel.boost] += 1
        # Preselected uniform choice expectation; never pick the highest revealed result.
        value = fmean(result.options) if result else 0
        storm, boosted = wheel.bonus == 'StormBonus', wheel.boost > 1
        returns['numbers'].append(value/20)
        returns['storm_chaser'].append(value*storm/2.7)
        returns['x_chaser'].append(value*boosted/7.8)
        returns['full_cover'].append(value*(1+storm+boosted)/30.5)
    wheel_report = {'rounds': wheel_rounds, 'symbol_counts': counts, 'boost_count_counts': boost_counts,
                    'winning_boost_value_counts': boost_values,
                    'gross_return_per_wager': {k: {'mean': fmean(v), 'mc95': [fmean(v)-1.96*stdev(v)/sqrt(wheel_rounds),
                                                                         fmean(v)+1.96*stdev(v)/sqrt(wheel_rounds)]}
                                              for k,v in returns.items()}}
    return {'seed': seed, 'configuration': model.configuration(), 'bonuses': results, 'wheel_simulation': wheel_report}


def render(report):
    config = report['configuration']
    lines = ['# 近似生成模型與保留日期驗證', '',
             f"模型：`{config['version']}`。使用者允許自擬演算法；這不是 Evolution 官方數學模型。",
             f"Bonus 僅使用 {config['training_before_utc']} 前的訓練資料擬合；之後的回合只用作下表驗證。Boost 另以使用者指定的公開 RTP 作外部約束，沒有用保留回合回調。", '',
             '## 無輪盤 boost 的條件派彩 EV', '',
             '每單位有效下注的派彩倍率；保留 Bonus 內部 Double／Global。Storm 與 Hot Spot 均為事前等機率選擇，未以最大值代替。', '',
             '| Bonus | 訓練目標 | 模型模擬 EV | 保留回合數 | 保留 EV（回合 bootstrap 95%） | CDF 最大距離 |',
             '| --- | ---: | ---: | ---: | --- | ---: |']
    for name, entry in report['bonuses'].items():
        held = entry.get('holdout')
        target = f"{entry['training_ev_target']:.4f}" if entry['training_ev_target'] is not None else '無盤面，不可識別'
        held_text = f"{held['ev']:.4f}（{held['bootstrap95'][0]:.4f}–{held['bootstrap95'][1]:.4f}）" if held else '不可識別'
        distance = f"{entry['holdout_cdf_distance']:.4f}" if held else '—'
        lines.append(f"| {name} | {target} | {entry['model_ev']:.4f} | {held['n'] if held else '—'} | {held_text} | {distance} |")
    battery = config['battery']
    fireball = config['fireball']
    lines += ['', 'CDF 距離比較整個派彩分布，不是顯著性檢驗。Storm 三道在同一回合內相關，EV 信賴區間以回合重抽樣；小樣本及極端尾部仍有很大不確定性。', '',
              '## Battery Charge：普通初始值互異的整組樣本', '',
              f"原始訓練資料有 {battery['source_configurations']} 組完整無 boost 初始配置；依使用者要求排除 {battery['excluded_repeated_regular_values']} 組普通初始值重複的盤面，保留 {battery['training_configurations']} 組。九個 Regular 初始值各不相同，Global ×2 符號不算普通數值；整組重抽保留順序與數值關係，不把每顆獨立隨機。這是本地生成約束，並非已識別所有官方可能盤面。",
              f"唯一 Double 的位置次數（從 1 開始）：`{json.dumps(battery['global_positions_1_based'], sort_keys=True)}`。",
              f"至少兩顆 2×–10×：{battery['multiple_low_2_to_10_count']} 組；前後五顆各至少一顆 30×–100×：{battery['high_30_to_100_in_each_half_count']} 組。這些是篩選後配置頻數，生成時權重另為原始訓練 EV 校準。",
              '保留原始完整樣本的 EV 作校準目標；只新增普通初始值互異約束，不強制 Double 位於前半段。紅／綠 3:1 是使用者提供的輪盤估計，並非由終止後截斷的事件頻率直接估計。整組配置以最小 KL 指數傾斜配合訓練 EV。', '',
              '## Fireball：每輪重建盤面', '',
              '影片只有一次落球、10× 結果，沒有 Double，不能據此推定每格真實落點率。16 排交錯 10／9 格扣除中央三個遮擋，留下 149 格；數值與 Double 位置每輪重新生成。',
              f"影片單一盤面每格等機率的條件 EV 為 {fireball['reference_single_board_uniform_ev']:.4f}×，只作參照。該張盤面的 12 個 Double 轉為每格機率先驗 12/149，生成時 Double 個數會變動；這個先驗不是官方機率。",
              '2-D 碰撞模擬只提供位置先驗：中央出射、邊界反彈、釘柱碰撞、阻力及低速落穴。出射角、尺寸、阻力、碰撞係數均未經多段影片校準。位置分布採 25% 物理先驗＋75% 均勻；此混合係數是假設，沒有用保留資料選擇。',
              f"物理先驗用了 {fireball['trials']:,} 條軌跡。Regular 數值用訓練最終派彩分布做 EM 混合擬合（含 Double 與倍率上限），再以最小 KL 校準 EV 至 {fireball['variable_board_calibrated_ev']:.4f}×。初始 Regular 只允許 5、10、15、20、30、40、50、60、75、100、125、150、200、500；500 每個 Regular 格固定機率 0.05%，這是「極少」的本地建模設定，並非官方頻率。未保證每輪高額格數固定。",
              '每次重投沿用同一盤面與位置先驗，Double 對所有 Regular 加倍；未識別位置、價值、Double 分配是否存在官方相關性。', '',
              '## 其餘近似', '',
              '- 依使用者最新要求，號碼固定按 1–20 環形排列，每局下注鎖定後等機率重抽符合相同 Bonus 不相鄰（忽略 BadBeat，含 20／1 交界）的固定數量配置；每個號碼事前均可對應各 Bonus，避免固定 Storm 號碼的高 RTP。Storm Chaser／X Chaser 以固定 2.7／7.8 費用，在所有對應號碼各代投一份，與原注合併。',
              '- Hot Spot：12 列 × 9 欄，參考盤面做循環位移；一個 100× 為主，兩個的機率暫設 20%。隨機 3×3 區域翻倍，上下與左右均相通，允許跨界。此 EV 是模板估計，缺歷史全盤驗證。',
              '- Storm：重抽訓練三道起始總和，將總和構造成八格 Regular 的子集；盤面依使用者指定固定為 400／30、50／200、15／20、100／Global、10。每道只從不啟用、×2、×3、×5 中選一種；條件分類機率依訓練頻數平滑，配置權重重擬以保留訓練 EV。這不等於已還原官方完整盤面，來源核對見 STORM_REVIEW.md。',
              '- Monster Mash：重抽三個已解碼捲軸。依使用者更新，Regular 為 1–50，金色 Special／Global 為 ×4／×5／×6，最多兩個 Special；保留歷史捲軸型別結構並用 1% 先驗補齊數值支持集；原始 Special 數值與來源已解碼派彩的語意不同，因此重新校準配置權重以保留訓練 EV，並非已識別官方原始捲軸。',
              '- 每輪 boost 數量仍為 2–5，倍率仍為已觀測 ×2–×50。以訓練最大熵與池化頻數作先驗，最小 KL 調整 K 與各 Bonus 的 boost 倍率權重，配合公開 RTP；這些是校準權重，不是已觀測的官方頻率。',
              '- 結算依使用者確認：有效下注 × 最終倍率，不另退本金；沒有金額上限。', '',
              '## 整輪模擬診斷', '',
              '以下是獨立 Monte Carlo 診斷；實際生成模型的公式期望已按下一節校準，不能再依這批短期結果調參。全包每輪成本 30.5× base bet。每局使用 Hot Spot 全盤／Storm 三道均值作事前均勻選擇的無偏估計，降低選擇噪音，並非實際向玩家派發均值。低頻大倍率仍造成抽樣誤差。', '',
              '| 下注 | 模型回報率 | Monte Carlo 95% 近似區間 |', '| --- | ---: | ---: |']
    for key, values in report['wheel_simulation']['gross_return_per_wager'].items():
        lines.append(f"| {key} | {values['mean']:.4%} | {values['mc95'][0]:.4%}–{values['mc95'][1]:.4%} |")
    calibration = config['rtp_calibration']
    lines += ['', '## 公開 RTP 約束與解析驗證', '',
              '使用者指定的 [LiveCasinoData 頁面](https://livecasinodata.com/games/lightning-storm/rtp)給出號碼與 Chaser 95.12%–95.13%；[Loto Québec 公開規則第 9 頁](https://assets.lotoquebec.com/ressources/assets/v3/assets/blt8296e79a7001648c/bltbfd23ddc1131401b/681e39145c0fad54d95dac98/Lightning_Storm_EN.pdf)細分為號碼 95.13%、Storm Chaser 95.12%、X Chaser 95.13%，屬沒有金額派彩上限的口徑。檢視日期 2026-12-10。', '',
              '| 下注 | 公開目標／成本加權目標 | 校準後公式期望 |', '| --- | ---: | ---: |']
    for key in ('numbers','storm_chaser','x_chaser','full_cover'):
        target = calibration['targets'].get(key, (20*.9513+2.7*.9512+7.8*.9513)/30.5)
        lines.append(f"| {key} | {target:.6%} | {calibration['analytic'][key]:.6%} |")
    lines += ['',
              '先計算每種 Bonus 在各 boost 下、含 10,000／20,000 倍率上限的期望值。Battery 用紅／綠遞迴，Monster 枚舉配置，Storm 枚舉不啟用／單一 Global，Hot Spot 用位移平均；Fireball 改用隨機 Double 位置機率質量的精確矩，消除原先 2,000 張 Double mask 的校準抽樣誤差。',
              '以類別數量狀態的動態規劃，精確計算加權無放回抽取 boost 格位的包含機率，再調整 K 權重、Storm 的 boost 倍率權重及其他 Bonus 的共同倍率傾斜，解出三個 RTP 約束。無 boost 的 Bonus 均值保持原訓練目標；沒有按玩家餘額、下注或輸贏補發派彩。',
              f"平均 boost 格數從先驗約 {sum(int(k)*w for k,w in zip(config['boost_count_distribution'],calibration['prior_boost_count_weights'])):.6f} 調為 {calibration['fitted_mean_boost_count']:.6f}；實際配置權重、各 boost 的 Bonus EV 和條件機率保存在 JSON。",
              '所有單號在下注時尚未知道新 Bonus 配置，事前 RTP 相同。當局 feature 已揭曉後的條件 EV 不等同於下一局可投注的 RTP；每局鎖定下注後，只重新分配 Bonus 位置，號碼維持環形順序。Hot Spot／Storm 的解析口徑是假設事前隨機選格／選閃電，不能把事後最高值當成玩家派彩。',
              '網站的 Bonus 平均倍率、分位數及歷史最大值不是各種下注的 RTP，Hot Spot／Storm 的 tracker 摘要亦可能是全盤／三道最大值，沒有把這些平均值直接當玩家期望。四種 Bonus 上限維持 10,000×，Storm 維持 20,000×；沒有額外金額封頂。', '']
    lines += ['', '若要提高官方接近程度，優先補完整 Fireball 多局盤面與落球、Hot Spot 全盤及每輪 20 格 boost；目前不能從 EV 相近推論分布已完全還原。', '',
              '## 重現', '', '```powershell', 'py -3.13 -m tools.build_physics --trials 5000',
              'py -3.13 -m tools.calibrate_model', 'py -3.13 -m lightning_storm --sample 20 --seed 42', '```', '',
              '`data/approximate_model.json` 保存配置；`data/model_validation.json` 保存分布、樣本數及整輪診斷。原始資料來源與 SHA-256 見 `data/raw/manifest.json`，來源授權歸屬見 [RESEARCH.md](RESEARCH.md)。', '']
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--samples', type=int, default=10000)
    parser.add_argument('--wheel-rounds', type=int, default=1000000)
    args = parser.parse_args()
    if min(args.samples, args.wheel_rounds) < 2:
        parser.error('At least two samples/rounds are required')
    report = validate(samples=args.samples, wheel_rounds=args.wheel_rounds)
    for path, content in [('data/model_validation.json', report), ('data/approximate_model.json', report['configuration'])]:
        (ROOT/path).write_text(json.dumps(content, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    (ROOT/'docs/MODEL_VALIDATION.md').write_text(render(report), encoding='utf-8')
    print(json.dumps({k: {'model_ev': v['model_ev'], 'holdout': v.get('holdout')} for k,v in report['bonuses'].items()}, indent=2))


if __name__ == '__main__':
    main()
