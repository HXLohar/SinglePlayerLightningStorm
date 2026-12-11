from itertools import permutations, product
from math import prod
import unittest

from lightning_storm.model import ApproximateModel, fireball_distribution
from lightning_storm.rtp import TARGETS, boost_probabilities, double_mass_moments, value_distribution


class RTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model=ApproximateModel(seed=317)

    def test_fireball_moments_match_exhaustive_variable_double_boards(self):
        weights=(.1,.3,.6)
        probability=.2
        moments=double_mass_moments(weights,probability,14)
        observed={}
        mass=0.
        for mask in product((0,1),repeat=3):
            if sum(mask) in (0,3):
                continue
            p=prod(probability if flag else 1-probability for flag in mask)
            mass+=p
            law=fireball_distribution([None if flag else 5 for flag in mask],weights)
            for value,weight in law.items():
                observed[value]=observed.get(value,0)+p*weight
        actual=value_distribution(5,moments)
        self.assertAlmostEqual(sum(actual.values()),1)
        for value,weight in observed.items():
            self.assertAlmostEqual(actual[value],weight/mass)

    def test_boost_inclusion_matches_ordered_enumeration(self):
        populations=('A','A','B')
        weights=(2.,2.,1.)
        result=boost_probabilities({'A':2,'B':1},{'A':2.,'B':1.},maximum=2)
        expected={'A':0.,'B':0.}
        for first,second in permutations(range(3),2):
            p=weights[first]/sum(weights)*weights[second]/(sum(weights)-weights[first])
            for index in (first,second):
                expected[populations[index]]+=p
        self.assertAlmostEqual(result[2]['A'],expected['A']/2)
        self.assertAlmostEqual(result[2]['B'],expected['B'])
        self.assertAlmostEqual(result[1]['A'],.4)

    def test_targets_and_every_number_are_matched_analytically(self):
        result=self.model.rtp_calibration['analytic']
        for name,target in TARGETS.items():
            self.assertAlmostEqual(result[name],target,places=10)
        for value in result['per_number'].values():
            self.assertAlmostEqual(value,.9513,places=10)
        self.assertAlmostEqual(result['full_cover'],.9512911475409836,places=10)
        self.assertTrue(all(p>0 for p in self.model.boost_count_weights))
        self.assertAlmostEqual(sum(self.model.boost_count_weights),1)
        for weights in self.model.boost_value_weights.values():
            self.assertAlmostEqual(sum(weights),1)

    def test_ordered_numbers_and_nonadjacent_features_change_after_bets_lock(self):
        model=ApproximateModel(seed=71)
        layouts=set()
        for _ in range(30):
            _,_,assignments=model.draw()
            self.assertEqual(model.number_order,tuple(range(1,21)))
            self.assertTrue(all(model.symbols[i]!=model.symbols[i-1] for i in range(20)))
            layouts.add(model.symbols)
            self.assertEqual(tuple(assignments[n-1][0] for n in model.number_order),model.symbols)
        self.assertGreater(len(layouts),25)

    def test_all_bonuses_keep_user_caps_and_exact_no_boost_means(self):
        evs=self.model.rtp_calibration['bonus_ev_by_boost']
        for name in evs:
            if name in self.model.targets:
                self.assertAlmostEqual(evs[name][1],self.model.targets[name],places=8)
            cap=20000 if name=='StormBonus' else 10000
            for _ in range(80):
                result=self.model.bonus(name,boost=50)
                self.assertTrue(all(1<=value<=cap for value in result.options))


if __name__=='__main__':
    unittest.main()
