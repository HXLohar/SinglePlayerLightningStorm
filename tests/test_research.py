import unittest
import json
from tools.research import ROOT, analyze, bonus_evs, normalize_mirror, wilson


class ResearchTests(unittest.TestCase):
    def test_deduplication_does_not_hide_conflicts(self):
        row = [123, 'Leaf', None, 1, None, None]
        doc = {'fields': ['settled_at', 'outcome', 'number', 'payout', 'boost', 'bonus'], 'rounds': [row, row]}
        self.assertEqual(normalize_mirror(doc)[1], 1)
        doc['rounds'] = [row, [123, 'Fireball', '4', 10, None, None]]
        with self.assertRaisesRegex(ValueError, 'Conflicting'):
            normalize_mirror(doc)

    def test_wilson_zero_and_all_hits_are_not_zero_width(self):
        low, high = wilson(0, 100)
        self.assertAlmostEqual(low, 0)
        self.assertGreater(high, .03)
        low, high = wilson(100, 100)
        self.assertLess(low, .97)
        self.assertAlmostEqual(high, 1)

    def test_ev_excludes_wheel_boost_and_uses_preselected_storm_not_maximum(self):
        rows = [
            {'outcome': 'StormBonus', 'boost': None, 'payout': 300, 'bonus': {'o': [[100, 300], [15, 30], [40, 200]]}},
            {'outcome': 'StormBonus', 'boost': 2, 'payout': 20000, 'bonus': {'o': [[10000, 20000], [10, 20], [20, 40]]}},
            {'outcome': 'Fireball', 'boost': None, 'payout': 20, 'bonus': None},
            {'outcome': 'Fireball', 'boost': 5, 'payout': 100, 'bonus': None},
            {'outcome': 'HotSpot', 'boost': None, 'payout': 100, 'bonus': {'min': 3, 'max': 100}},
        ]
        result = bonus_evs(rows)
        storm = result['StormBonus']
        self.assertEqual(storm['no_wheel_boost']['n'], 1)
        self.assertAlmostEqual(storm['no_wheel_boost']['ev'], 530/3)
        self.assertEqual(storm['deboosted_same_path']['capped_or_incomplete_excluded'], 1)
        self.assertEqual(result['Fireball']['no_wheel_boost']['ev'], 20)
        self.assertEqual(result['Fireball']['deboosted_same_path']['ev'], 20)
        self.assertIsNone(result['HotSpot']['no_wheel_boost']['ev'])

    def test_frozen_sources_support_the_reported_formulas(self):
        raw = ROOT/'data/raw'
        mirror = json.loads((raw/'casinodrop-history.json').read_text(encoding='utf-8-sig'))
        upstream = [r for p in raw.glob('casinoscores-*.json') for r in json.loads(p.read_text(encoding='utf-8-sig'))]
        result = analyze(mirror, upstream)
        self.assertGreaterEqual(result['rounds'], 5000)
        self.assertEqual(result['train_rounds']+result['validation_rounds'], result['rounds'])
        for checked, matches in [('monster_checked', 'monster_matches'), ('storm_offers_checked', 'storm_offers_matches'),
                                 ('fireball_checked', 'fireball_final_matches'), ('battery_green_checked', 'battery_green_matches')]:
            self.assertGreater(result['formula_audit'][checked], 0)
            self.assertEqual(result['formula_audit'][checked], result['formula_audit'][matches])
        self.assertFalse(result['model_candidates']['approved_for_generation'])
        from lightning_storm.core import SYMBOL_COUNTS
        self.assertEqual(result['model_candidates']['wheel_counts'], SYMBOL_COUNTS)
        boost = result['boost_analysis']
        self.assertEqual(boost['boosted_winning_rounds'], 345)
        self.assertIsNone(boost['full_wheel_boost_count_distribution'])
        self.assertAlmostEqual(boost['estimated_mean_boosted_spots'], 20*345/2848)
        self.assertAlmostEqual(sum(r['share_of_observed_boosts'] for r in boost['winning_boost_value_distribution']), 1)


if __name__ == '__main__':
    unittest.main()
