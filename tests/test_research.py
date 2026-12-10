import unittest
import json
from tools.research import ROOT, analyze, normalize_mirror, wilson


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


if __name__ == '__main__':
    unittest.main()
