from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
import tempfile
import unittest

from lightning_storm import Bets, ResolvedRound, Session, WheelResult, read_session
from lightning_storm.bonuses import monster_mash
from lightning_storm.model import ApproximateModel, battery_ev, fireball_distribution, tilt_weights, value_kernel, FIREBALL_VALUES, FIREBALL_500_PROBABILITY
from lightning_storm.physics import estimate_landings, geometry


class ModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = ApproximateModel(seed=42)

    def test_analytic_calibrations_use_training_targets(self):
        m = self.model
        self.assertAlmostEqual(sum(w*battery_ev(b) for w,b in zip(m.battery_weights, m.batteries)), m.targets['BatteryCharger'])
        self.assertAlmostEqual(sum(w*monster_mash(b).options[0] for w,b in zip(m.monster_weights,m.monsters)), m.targets['MonsterMash'])
        self.assertAlmostEqual(m.fireball_analytic_ev, m.targets['Fireball'])
        self.assertAlmostEqual(sum(m.fireball_fitted_distribution.values()), 1)
        self.assertTrue(all(r['settled_at'] < min(v['settled_at'] for v in m.validation) for r in m.training))
        with self.assertRaises(ValueError):
            tilt_weights([1, 2], 3)

    def test_battery_has_unique_initial_values_and_keeps_later_double_evidence(self):
        m = self.model
        self.assertEqual(m.battery_source_count, 219)
        self.assertEqual(len(m.batteries), 87)
        self.assertTrue(all(len({v for k,v in b if k == 'Regular'}) == 9 for b in m.batteries))
        self.assertTrue(any(any(k == 'Global' for k,v in b[5:]) for b in m.batteries))
        self.assertEqual(set(sum(k == 'Global' for k,v in b) for b in m.batteries), {1})
        boards = set()
        colors = Counter()
        for _ in range(3000):
            result = m.bonus('BatteryCharger')
            self.assertEqual(len({v for k,v in result.metadata['batteries'] if k == 'Regular'}), 9)
            boards.add(result.metadata['batteries'])
            colors.update(result.metadata['outcomes'])
        self.assertGreater(len(boards), 50)
        self.assertAlmostEqual(colors['green']/sum(colors.values()), .25, delta=.025)

    def test_fireball_boards_vary_values_and_double_counts(self):
        results = [self.model.bonus('Fireball') for _ in range(200)]
        self.assertGreater(len({r.metadata['double_count'] for r in results}), 10)
        self.assertEqual(len({r.metadata['pockets'] for r in results}), 200)
        self.assertTrue(all(len(r.metadata['pockets']) == 149 for r in results))
        self.assertGreater(sum(r.metadata['outlier_count'] >= 2 for r in results), 180)
        self.assertTrue(all(0 < r.options[0] <= 10000 for r in results))

    def test_requested_monster_and_fireball_initial_value_support(self):
        m=self.model
        self.assertEqual(m.fireball_values,FIREBALL_VALUES)
        self.assertEqual(m.fireball_value_weights[-1],FIREBALL_500_PROBABILITY)
        self.assertEqual(FIREBALL_500_PROBABILITY,.0005)
        regulars=set();gold=set()
        for reels in m.monsters:
            for kind,value in reels:
                (regulars if kind=='Regular' else gold).add(value)
        self.assertEqual(regulars,set(range(1,51)))
        self.assertEqual(gold,{4,5,6})
        for _ in range(100):
            monster=m.bonus('MonsterMash')
            self.assertTrue(all(1<=v<=50 if k=='Regular' else v in (4,5,6) for k,v in monster.metadata['reels']))
            fire=m.bonus('Fireball')
            self.assertTrue(all(v is None or v in FIREBALL_VALUES for v in fire.metadata['pockets']))

    def test_fireball_exact_fixed_board_distribution_includes_double_and_cap(self):
        law = fireball_distribution([None]+[5]*148, [1/149]*149)
        self.assertAlmostEqual(sum(law.values()), 1)
        self.assertAlmostEqual(sum(v*p for v,p in law.items()), 5*148/147, delta=.000001)
        kernel = value_kernel(5, [(1/149, 1)])
        self.assertEqual(set(law), set(kernel))
        for value in law:
            self.assertAlmostEqual(law[value], kernel[value])

    def test_storm_single_global_and_top_400_match_the_display_board(self):
        factors = set()
        for probabilities in self.model.storm_factor_probabilities.values():
            self.assertAlmostEqual(sum(probabilities),1)
        for _ in range(2000):
            result = self.model.bonus('StormBonus')
            self.assertEqual(tuple(result.metadata['regulars']),(400,30,50,200,15,20,100,10))
            for event in result.events[1:]:
                self.assertLessEqual(len(event['global_indices']),1)
                factors.add(event['global_factor'])
                self.assertEqual(event['sum'],sum(result.metadata['regulars'][i] for i in event['regular_indices']))
                self.assertEqual(event['final'],min(event['sum']*event['global_factor'],20000))
        self.assertEqual(factors,{1,2,3,5})

    def test_fixed_seed_draws_and_full_boost_assignments(self):
        a, b = ApproximateModel(seed=87), ApproximateModel(seed=87)
        for _ in range(40):
            outcome = a.draw()
            self.assertEqual(outcome, b.draw())
            wheel, result, assignments = outcome
            self.assertEqual(tuple(assignments[n-1][0] for n in a.number_order), a.symbols)
            self.assertEqual(a.number_order,b.number_order)
            self.assertEqual(sorted(a.number_order),list(range(1,21)))
            self.assertEqual(Counter(name for name, boost in assignments),
                             {'BatteryCharger':6,'MonsterMash':5,'Fireball':4,'HotSpot':4,'StormBonus':1})
            self.assertIn(sum(boost > 1 for name,boost in assignments), (2,3,4,5))
            if result:
                self.assertEqual(result.boost, wheel.boost)

    def test_portrait_hotspot_one_or_two_peaks_and_nine_doubled_cells(self):
        counts = set()
        wraps = 0
        for _ in range(100):
            result = self.model.bonus('HotSpot')
            self.assertEqual((result.metadata['rows'], result.metadata['columns']), (12,9))
            counts.add(result.metadata['base_board'].count(100))
            cells = result.metadata['doubled_cells']
            wraps += (0 in {i//9 for i in cells} and 11 in {i//9 for i in cells}) or (0 in {i%9 for i in cells} and 8 in {i%9 for i in cells})
            self.assertEqual(len(set(cells)), 9)
            self.assertEqual(len({i//9 for i in cells}), 3)
            self.assertEqual(len({i%9 for i in cells}), 3)
        self.assertEqual(counts, {1,2})
        self.assertGreater(wraps,0)

    def test_physical_prior_geometry_and_reproducibility(self):
        rows = self.model.reference['fireball']['rows']
        points = geometry(rows)
        self.assertEqual(len(points), 149)
        # Twelve Double cells are evidence for this one reference board only.
        self.assertEqual(sum(p['value'] is None for p in points), 12)
        run = estimate_landings(rows, trials=50)
        self.assertEqual(run, estimate_landings(rows, trials=50))
        self.assertAlmostEqual(sum(run['physical_prior_weights']), 1)
        self.assertEqual(sum(run['raw_counts']), 50)
        self.assertTrue(all(p > 0 for p in run['physical_prior_weights']))

    def test_only_multiplier_paid_no_extra_stake_return(self):
        with tempfile.TemporaryDirectory() as directory, Session(directory) as session:
            record = session.record_round('fireball30', Bets.from_numbers({5:5}), ResolvedRound(WheelResult(5,'Fireball'),30))
            self.assertEqual(record['payout'], 3000)
            self.assertEqual(record['balance_after'], 12900)

    def test_sample_command_saves_configuration_and_complete_details(self):
        from lightning_storm.__main__ import sample
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(StringIO()):
            archive = read_session(sample(directory, 5, seed=42))
        self.assertEqual(len(archive['rounds']),5)
        first = archive['rounds'][0]['payload']['result']['details']
        self.assertTrue(first['model_configuration']['status'].startswith('explicit approximate'))
        self.assertEqual(len(first['wheel_assignments']),20)


if __name__ == '__main__':
    unittest.main()
