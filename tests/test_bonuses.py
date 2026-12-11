import unittest
from random import Random
from collections import Counter
from lightning_storm import Bets, Session, WheelResult, read_session
from lightning_storm.bonuses import battery_charger, fireball, hot_spot, lightning_storm, monster_mash, spin_wheel, symbol_layout
import tempfile


class BonusTests(unittest.TestCase):
    def test_random_layout_has_no_matching_circular_neighbors(self):
        rng=Random(91)
        counts={'BatteryCharger':6,'MonsterMash':5,'Fireball':4,'HotSpot':4,'StormBonus':1}
        layouts=set()
        for _ in range(500):
            layout=symbol_layout(rng=rng)
            self.assertEqual(Counter(layout),counts)
            self.assertTrue(all(layout[i]!=layout[i-1] for i in range(20)))
            layouts.add(layout)
        self.assertGreater(len(layouts),450)

    def test_hotspot_doubles_exactly_nine_cells_after_boost(self):
        board = [3]*108
        board[10] = 100
        area = [r*9+c for r in range(3) for c in range(3)]
        result = hot_spot(board, area, boost=5)
        self.assertEqual(result.options[10], 1000)
        self.assertEqual(result.options[50], 15)
        self.assertEqual(sum(a != b*5 for a, b in zip(result.options, board)), 9)
        self.assertEqual(result.summary['mean'], sum(result.options)/108)
        observed = result.resolved(WheelResult(1, 'HotSpot', 5))
        self.assertIsNone(observed.multiplier)
        self.assertEqual(result.resolved(WheelResult(1, 'HotSpot', 5), 10).multiplier, 1000)

    def test_hotspot_rejects_invalid_or_scattered_cells_and_caps(self):
        for cells in [range(8), [0]*9, range(9)]:
            with self.assertRaises(ValueError):
                hot_spot([3]*108, cells)
        result = hot_spot([1000]*108, [r*9+c for r in range(3) for c in range(3)], boost=50)
        self.assertEqual(set(result.options), {10000})

    def test_storm_matches_requested_addition_and_global_examples(self):
        result = lightning_storm([100, 15, 25, 5, 10, 20, 30, 50], [3, 2, 5],
                                  [([0], 0), ([1], 1), ([1, 2], 2)])
        self.assertEqual(result.options, (300, 30, 200))
        self.assertAlmostEqual(result.summary['mean'], 530/3)
        third = result.events[3]
        self.assertEqual((third['sum'], third['global_factor'], third['final']), (40, 5, 200))

    def test_storm_boost_applies_only_to_regulars_and_cap_is_final(self):
        result = lightning_storm([100]*8, [5, 10, 20], [([0, 1], 0), ([0], None), ([0, 1, 2], 2)], boost=50)
        self.assertEqual(result.options, (20000, 5000, 20000))
        self.assertEqual(result.events[1]['global_factor'], 5)
        for strikes in [[([0, 0], None)]*3, [([8], None)]*3, [([0], 3)]*3]:
            with self.assertRaises(ValueError):
                lightning_storm([10]*8, [2, 3, 5], strikes)

    def test_multiple_storm_globals_multiply_once_each(self):
        result = lightning_storm([100]*8, [2, 3, 5], [([0], [0, 1]), ([0], [0, 1, 2]), ([0, 1], [])])
        self.assertEqual(result.options, (600, 3000, 200))
        self.assertEqual(result.events[2]['global_factor'], 30)
        with self.assertRaisesRegex(ValueError, 'twice'):
            lightning_storm([100]*8, [2, 3, 5], [([0], [0, 0])]*3)

    def test_monster_addition_and_global_product(self):
        self.assertEqual(monster_mash([('Regular', 10), ('Regular', 10), ('Regular', 5)]).options, (25,))
        result = monster_mash([('Regular', 10), ('Global', 6), ('Global', 5)], boost=4)
        self.assertEqual(result.options, (1200,))
        self.assertEqual(monster_mash([('Regular', 50), ('Global', 6), ('Global', 5)], boost=50).options, (10000,))
        self.assertEqual(monster_mash([('Regular',12),('Special',2),('Regular',4)]).options,(32,))
        self.assertEqual(monster_mash([('Special',2),('Regular',4),('Special',3)]).options,(24,))
        with self.assertRaisesRegex(ValueError,'two Special'):
            monster_mash([('Special',2)]*3)

    def test_battery_global_doubles_remaining_regulars_only(self):
        batteries = [('Global', 2)]+[('Regular', i) for i in range(1, 10)]
        result = battery_charger(batteries, ['green', 'red', 'green'], boost=4)
        self.assertEqual(result.options, (16,))
        self.assertEqual(result.events[2]['step'], 'global_double')
        self.assertEqual(result.events[2]['after'][0], 2)
        self.assertEqual(len([e for e in result.events if e['step'] == 'battery']), 3)

    def test_battery_last_automatic_and_incomplete_path(self):
        batteries = [('Global', 2)]+[('Regular', 10)]*9
        self.assertEqual(battery_charger(batteries, ['red']*9, boost=3).options, (30,))
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            battery_charger(batteries, ['red'])
        with self.assertRaisesRegex(ValueError, 'Unused'):
            battery_charger(batteries, ['red', 'green', 'red'])

    def test_fireball_double_relaunch_and_boost_once(self):
        result = fireball([None]+[5]*148, [0, 0, 1], boost=3)
        self.assertEqual(result.options, (60,))
        self.assertEqual(len([e for e in result.events if e['step'] == 'double']), 2)
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            fireball([None]+[5]*148, [0])

    def test_fireball_replaces_double_pockets_when_all_regulars_reach_cap(self):
        result = fireball([None]+[5000]*148, [0, 0])
        self.assertEqual(result.options, (10000,))
        self.assertIn('replace_doubles_at_cap', [e['step'] for e in result.events])

    def test_fireball_boost_alone_can_convert_all_doubles_to_cap(self):
        result=fireball([None]+[200]*148,[0],boost=50)
        self.assertEqual(result.options,(10000,))
        event=next(e for e in result.events if e['step']=='replace_doubles_at_cap')
        self.assertEqual(event['after'],(10000,)*149)

    def test_wheel_has_nineteen_leaf_and_twenty_single_number_sectors(self):
        class Fixed:
            def __init__(self, value): self.value = value
            def randrange(self, n):
                assert n == 39
                return self.value
        symbols = symbol_layout()
        assignments = [(bonus, 2) for bonus in symbols]
        results = [spin_wheel(assignments, rng=Fixed(i)) for i in range(39)]
        self.assertEqual(sum(w.number is None for w in results), 19)
        self.assertEqual([w.number for w in results[19:]], list(range(1, 21)))
        self.assertEqual(sum(w.bonus == 'StormBonus' for w in results), 1)
        from collections import Counter
        self.assertEqual(Counter(w.bonus for w in results if w.number is not None),
                         {'BatteryCharger': 6, 'MonsterMash': 5, 'Fireball': 4, 'HotSpot': 4, 'StormBonus': 1})
        with self.assertRaisesRegex(ValueError, 'boosted'):
            spin_wheel([(bonus, 1) for bonus in symbols])
        with self.assertRaisesRegex(ValueError, 'fixed counts'):
            spin_wheel([('Fireball', 2)]*20)

    def test_choice_validation_and_round_type_binding(self):
        result = hot_spot([3]*108, [r*9+c for r in range(3) for c in range(3)])
        with self.assertRaises(ValueError):
            result.resolved(WheelResult(1, 'StormBonus'), 0)
        for choice in [-1, 108, True]:
            with self.assertRaises(ValueError):
                result.resolved(WheelResult(1, 'HotSpot'), choice)

    def test_full_board_events_and_choice_survive_session_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            result = hot_spot([3]*108, [r*9+c for r in range(3) for c in range(3)], boost=2)
            with Session(directory) as session:
                path = session.path
                record = session.record_round('hotspot', Bets.full(), result.resolved(WheelResult(5, 'HotSpot', 2), 0))
                self.assertEqual(record['payout'], 480)
            details = read_session(path)['rounds'][0]['payload']['result']['details']
            self.assertEqual(len(details['options']), 108)
            self.assertEqual(len(details['metadata']['doubled_cells']), 9)
            self.assertEqual(details['choice'], 0)
            self.assertEqual(details['final_summary']['mean'], sum(details['options'])/108)

    def test_decoded_monster_reels_match_frozen_upstream_rounds(self):
        import json
        from tools.research import ROOT
        checked = 0
        for path in (ROOT/'data/raw').glob('casinoscores-*.json'):
            for event in json.loads(path.read_text(encoding='utf-8-sig')):
                wheel = event['data']['result']['wheelResult']
                bonus = wheel.get('bonusRound', {})
                if bonus.get('type') != 'MonsterMash':
                    continue
                reels = [bonus.get(k, {}) for k in ('topReel', 'middleReel', 'bottomReel')]
                if not all(r.get('multiplierType') in ('Regular', 'Global') for r in reels):
                    continue
                actual = monster_mash([(r['multiplierType'], r['multiplier']) for r in reels], boost=wheel.get('multiplier', 1))
                self.assertEqual(actual.options[0], wheel['maxMultiplier'])
                checked += 1
        self.assertGreater(checked, 300)

    def test_five_bonus_demo_writes_auditable_new_session(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from lightning_storm.__main__ import demo
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(StringIO()):
            path = demo(directory)
            archive = read_session(path)
            self.assertEqual(len(archive['rounds']), 5)
            self.assertEqual(archive['session']['status'], 'closed')
            self.assertEqual({r['payload']['result']['wheel']['bonus'] for r in archive['rounds']},
                             {'BatteryCharger', 'MonsterMash', 'Fireball', 'HotSpot', 'StormBonus'})


if __name__ == '__main__':
    unittest.main()
