"""Explicitly approximate, data-calibrated generation for the five bonus games.

No provider-internal probabilities are claimed. Inputs, fitting dates and assumptions
are exposed through configuration() and saved alongside generated bonus details.
"""
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import datetime
import hashlib
import json
from math import exp, prod
from pathlib import Path
from random import Random
from statistics import fmean

from .bonuses import battery_charger, fireball, hot_spot, lightning_storm, monster_mash, spin_wheel, symbol_layout
from .core import BONUS_CAPS, SYMBOL_COUNTS, WheelResult, canonical
from .rtp import TARGETS, SOURCES, boost_probabilities, common_tilt, double_mass_moments, expected_returns, value_distribution

ROOT = Path(__file__).resolve().parents[1]
STORM_FACTORS = (1, 2, 3, 5)
FIREBALL_VALUES = (5,10,15,20,30,40,50,60,75,100,125,150,200,500)
FIREBALL_500_PROBABILITY = .0005


def tilt_weights(utilities, target, priors=None):
    """Minimum-KL exponential tilt to match one declared mean constraint."""
    utilities = tuple(utilities)
    priors = tuple(priors or [1]*len(utilities))
    if not utilities or not min(utilities) <= target <= max(utilities):
        raise ValueError(f'Calibration target {target} is outside the supplied support')
    span = max(max(utilities)-min(utilities), 1)
    def weights(parameter):
        raw = [p*exp(parameter*(u-target)/span) for u, p in zip(utilities, priors)]
        total = sum(raw)
        return [v/total for v in raw]
    low, high = -100., 100.
    for _ in range(70):
        middle = (low+high)/2
        mean = sum(w*u for w, u in zip(weights(middle), utilities))
        if mean < target:
            low = middle
        else:
            high = middle
    return weights((low+high)/2)


def battery_ev(batteries, green=.25, index=0, factor=1):
    kind, value = batteries[index]
    if index == 9:
        return min(value*factor, 10000) if kind == 'Regular' else value
    if kind == 'Global':
        return green*battery_ev(batteries, green, index+1, factor*2)+(1-green)*battery_ev(batteries, green, index+1, factor)
    return green*min(value*factor, 10000)+(1-green)*battery_ev(batteries, green, index+1, factor)


def fireball_distribution(pockets, weights):
    if len(pockets) != len(weights) or abs(sum(weights)-1) > 1e-8:
        raise ValueError('Pocket probabilities must sum to one')
    double = sum(w for v, w in zip(pockets, weights) if v is None)
    if not 0 <= double < 1:
        raise ValueError('A Regular landing must remain possible')
    result = defaultdict(float)
    multiplier, reach = 1, 1.
    while True:
        if all(min(v*multiplier, 10000) == 10000 for v in pockets if v is not None):
            result[10000] += reach
            break
        for value, weight in zip(pockets, weights):
            if value is not None:
                result[min(value*multiplier, 10000)] += reach*weight
        reach *= double
        multiplier *= 2
    return dict(result)


def cdf_distance(distribution, samples):
    observed = Counter(samples)
    left = right = distance = 0.
    for value in sorted(set(distribution) | set(observed)):
        left += distribution.get(value, 0)
        right += observed[value]/len(samples)
        distance = max(distance, abs(left-right))
    return distance


def value_kernel(value, double_masses):
    """Final multiplier law for one Regular value, averaged over variable-board Double masses."""
    result = defaultdict(float)
    for double, board_probability in double_masses:
        reach, current = 1., value
        while current < 10000:
            result[current] += board_probability*reach*(1-double)
            reach *= double
            current *= 2
        result[10000] += board_probability*reach
    return dict(result)


class ApproximateModel:
    def __init__(self, *, seed=None, root=ROOT):
        self.rng = Random(seed)
        self.root = Path(root)
        manifest = json.loads((self.root/'data/raw/manifest.json').read_text(encoding='utf-8-sig'))
        documents = {}
        for entry in manifest['sources']:
            payload = (self.root/'data/raw'/entry['path']).read_bytes()
            if hashlib.sha256(payload).hexdigest() != entry['sha256']:
                raise ValueError('Research source checksum mismatch')
            documents[entry['path']] = json.loads(payload.decode('utf-8-sig'))
        self.reference = json.loads((self.root/'data/reference_boards.json').read_text(encoding='utf-8'))
        self.physics = json.loads((self.root/'data/fireball_physics.json').read_text(encoding='utf-8'))
        metrics = json.loads((self.root/'data/research_metrics.json').read_text(encoding='utf-8'))
        cutoff = int(datetime.fromisoformat(metrics['split_utc']).timestamp())
        mirror = documents['casinodrop-history.json']
        rows = [dict(zip(mirror['fields'], r)) for r in mirror['rounds']]
        self.training = [r for r in rows if r['settled_at'] < cutoff]
        self.validation = [r for r in rows if r['settled_at'] >= cutoff]
        self.targets = {}
        for name in ('BatteryCharger', 'MonsterMash', 'Fireball', 'StormBonus'):
            sample = [r for r in self.training if r['outcome'] == name and not r['boost']]
            self.targets[name] = fmean(fmean(o[1] for o in r['bonus']['o']) if name == 'StormBonus' else r['payout'] for r in sample)
        fingerprint = canonical({'sources': manifest['sources'], 'reference': self.reference,
                                 'physics': self.physics, 'split': metrics['split_utc'], 'rtp_targets':TARGETS})
        self.version = 'approx-v11-unique-battery-'+hashlib.sha256(fingerprint.encode()).hexdigest()[:12]
        self.split = metrics['split_utc']
        numbered = [r for r in self.training if r['outcome'] != 'Leaf']
        boosted = [r for r in numbered if r['boost']]
        self.boost_counts = (2, 3, 4, 5)
        self.mean_boost_count = 20*len(boosted)/len(numbered)
        self.boost_count_weights = tilt_weights(self.boost_counts, self.mean_boost_count)
        pooled = Counter(int(r['boost']) for r in boosted)
        self.boost_values = tuple(sorted(pooled))
        self.boost_value_weights = {}
        self.boost_slot_weights = {}
        for bonus in SYMBOL_COUNTS:
            if bonus == 'Leaf':
                continue
            sample = [r for r in numbered if r['outcome'] == bonus]
            counts = Counter(int(r['boost']) for r in sample if r['boost'])
            self.boost_value_weights[bonus] = [counts[v]+10*pooled[v]/len(boosted) for v in self.boost_values]
            self.boost_slot_weights[bonus] = (sum(counts.values())+.5)/(len(sample)+1)
        events = {e['id']: e for name, values in documents.items() if name.startswith('casinoscores-') for e in values}
        self.batteries = []
        self.monsters = []
        for event in events.values():
            data = event['data']
            if datetime.fromisoformat(data['settledAt'].replace('Z', '+00:00')).timestamp() >= cutoff:
                continue
            wheel = data['result']['wheelResult']
            if wheel.get('multiplier', 1) != 1:
                continue
            bonus = wheel.get('bonusRound', {})
            if bonus.get('type') == 'BatteryCharger':
                self.batteries.append(tuple((b['multiplier']['type'], b['multiplier']['initialValue']) for b in bonus['batteries']))
            elif bonus.get('type') == 'MonsterMash':
                self.monsters.append(tuple((bonus[k]['multiplierType'],
                                            bonus[k]['multiplier']) for k in ('topReel', 'middleReel', 'bottomReel')))
        self.battery_source_count = len(self.batteries)
        # Keep whole observed boards while enforcing distinct Regular initial values.
        self.batteries = [b for b in self.batteries if len({v for k,v in b if k == 'Regular'}) == 9]
        self.battery_weights = tilt_weights([battery_ev(b) for b in self.batteries], self.targets['BatteryCharger'])
        # Keep observed reel-type relationships, with the newly requested value support.
        self.monsters=[tuple((kind,max(1,min(50,value)) if kind=='Regular' else max(4,min(6,value))) for kind,value in reels) for reels in self.monsters]
        empirical=len(self.monsters)
        self.monsters.extend((('Regular',value),('Special',4),('Special',6)) for value in range(1,51))
        self.monsters.extend((('Regular',1),('Special',factor),('Regular',1)) for factor in (4,5,6))
        priors=[.99/empirical]*empirical+[.01/53]*53
        self.monster_weights = tilt_weights([monster_mash(r).options[0] for r in self.monsters], self.targets['MonsterMash'],priors)
        self._prepare_storm()
        self._prepare_fireball()
        self._prepare_rtp()
        self.symbols = symbol_layout(rng=self.rng)
        self.number_order = tuple(range(1,21))

    def _prepare_storm(self):
        rows = [r for r in self.training if r['outcome'] == 'StormBonus' and not r['boost']]
        self.storm_profiles = []
        counts = defaultdict(Counter)
        pooled = Counter()
        for row in rows:
            sums = []
            for start, final in row['bonus']['o']:
                factor = final/start
                if factor not in STORM_FACTORS:
                    raise ValueError('Observed unboosted Storm factor must be 1, 2, 3 or 5')
                sums.append(int(start))
                counts[start][factor] += 1
                counts[start]['n'] += 1
                pooled[factor] += 1
                pooled['n'] += 1
            self.storm_profiles.append(tuple(sums))
        self.storm_factor_probabilities = {
            value: tuple((count[factor]+5*(pooled[factor]+.5)/(pooled['n']+2))/(count['n']+5)
                         for factor in STORM_FACTORS) for value,count in counts.items()}
        utilities = [fmean(value*sum(p*factor for p,factor in zip(self.storm_factor_probabilities[value],STORM_FACTORS))
                           for value in profile) for profile in self.storm_profiles]
        self.storm_weights = tilt_weights(utilities, self.targets['StormBonus'])
        self.storm_boards = []
        for profile in self.storm_profiles:
            board = (400, 30, 50, 200, 15, 20, 100, 10)
            subsets = defaultdict(list)
            for mask in range(1, 256):
                indices = tuple(i for i in range(8) if mask & (1 << i))
                subsets[sum(board[i] for i in indices)].append(indices)
            self.storm_boards.append((board, [subsets[value] for value in profile]))

    def _prepare_fireball(self):
        reference_pockets = tuple(p['value'] for p in self.physics['pockets'])
        if len(reference_pockets) != 149:
            raise ValueError('Invalid Fireball physics artifact')
        physical = self.physics['physical_prior_weights']
        samples = [r['payout'] for r in self.training if r['outcome'] == 'Fireball' and not r['boost']]
        # Outcome-only records cannot identify individual positions after the board values change.
        self.physics_blend = .25
        self.fireball_weights = [(1-self.physics_blend)/149+self.physics_blend*w for w in physical]
        self.fireball_double_probability = self.reference['fireball']['double_probability_prior']
        prior_counts = Counter(v for v in reference_pockets if v is not None)
        prior_counts = {value:prior_counts.get(value,.25) for value in FIREBALL_VALUES}
        self.fireball_values = FIREBALL_VALUES
        prior = [prior_counts[v]/sum(prior_counts.values()) for v in self.fireball_values]
        self.fireball_moments = double_mass_moments(self.fireball_weights,self.fireball_double_probability,14)
        kernels = [value_distribution(v,self.fireball_moments) for v in self.fireball_values]
        observed = Counter(samples)
        probabilities = prior[:]
        for _ in range(100):
            expected = [10*p for p in prior]
            for value, count in observed.items():
                likelihoods = [p*k.get(value, 0) for p, k in zip(probabilities, kernels)]
                total = sum(likelihoods)
                if total <= 0:
                    raise ValueError('Fireball support does not explain an observed outcome')
                expected = [a+count*b/total for a, b in zip(expected, likelihoods)]
            total = sum(expected)
            probabilities = [v/total for v in expected]
        utilities = [sum(v*p for v, p in kernel.items()) for kernel in kernels]
        rare=FIREBALL_500_PROBABILITY
        rest=tilt_weights(utilities[:-1],(self.targets['Fireball']-rare*utilities[-1])/(1-rare),probabilities[:-1])
        self.fireball_value_weights = [(1-rare)*weight for weight in rest]+[rare]
        self.fireball_analytic_ev = sum(w*u for w, u in zip(self.fireball_value_weights, utilities))
        self.fireball_fitted_distribution = defaultdict(float)
        for weight, kernel in zip(self.fireball_value_weights, kernels):
            for value, probability in kernel.items():
                self.fireball_fitted_distribution[value] += weight*probability
        p = self.fireball_double_probability
        self.fireball_expected_doubles = (149*p-149*p**149)/(1-(1-p)**149-p**149)
        reference_uniform = fireball_distribution(reference_pockets, [1/149]*149)
        self.fireball_reference_uniform_ev = sum(v*p for v, p in reference_uniform.items())

    def _prepare_rtp(self):
        counts = {name:count for name,count in SYMBOL_COUNTS.items() if name != 'Leaf'}
        grid = self.reference['hotspot']['board']
        hotspot_ev = (sum(map(sum,grid))-(1-self.reference['hotspot']['two_peak_probability'])*50)/108*13/12
        evs = {name:{} for name in counts}
        for boost in (1,)+self.boost_values:
            evs['BatteryCharger'][boost] = sum(w*battery_ev(b,factor=boost) for w,b in zip(self.battery_weights,self.batteries))
            evs['MonsterMash'][boost] = sum(w*monster_mash(reels,boost=boost).options[0] for w,reels in zip(self.monster_weights,self.monsters))
            evs['HotSpot'][boost] = hotspot_ev*boost
            evs['Fireball'][boost] = sum(w*sum(v*p for v,p in value_distribution(value*boost,self.fireball_moments).items())
                                        for w,value in zip(self.fireball_value_weights,self.fireball_values))
            evs['StormBonus'][boost] = 0.
            for weight,profile in zip(self.storm_weights,self.storm_profiles):
                for value in profile:
                    for probability,factor in zip(self.storm_factor_probabilities[value],STORM_FACTORS):
                        evs['StormBonus'][boost] += weight/3*probability*min(value*boost*factor,20000)
        by_count = boost_probabilities(counts,self.boost_slot_weights)
        def inclusion(weights):
            return {name:sum(w*by_count[k][name] for w,k in zip(weights,self.boost_counts)) for name in counts}
        before = expected_returns(counts,inclusion(self.boost_count_weights),evs,self.boost_values,self.boost_value_weights)
        prior_k = self.boost_count_weights[:]
        prior_values = {name:[p/sum(weights) for p in weights] for name,weights in self.boost_value_weights.items()}
        # Number payout minus boosted payout fixes the required unboosted contribution.
        no_boost_target = 39*(20*TARGETS['numbers']-7.8*TARGETS['x_chaser'])
        utilities = [sum(counts[name]*(1-by_count[k][name])*evs[name][1] for name in counts) for k in self.boost_counts]
        self.boost_count_weights = tilt_weights(utilities,no_boost_target,prior_k)
        included = inclusion(self.boost_count_weights)
        storm_target = (39*2.7*TARGETS['storm_chaser']-(1-included['StormBonus'])*evs['StormBonus'][1])/included['StormBonus']
        self.boost_value_weights['StormBonus'] = tilt_weights([evs['StormBonus'][v] for v in self.boost_values],storm_target,prior_values['StormBonus'])
        remaining = [name for name in counts if name != 'StormBonus']
        x_target = 39*7.8*TARGETS['x_chaser']-included['StormBonus']*storm_target
        rows = common_tilt([[evs[name][v] for v in self.boost_values] for name in remaining],
                           [prior_values[name] for name in remaining],
                           [counts[name]*included[name] for name in remaining],x_target)
        for name,weights in zip(remaining,rows):
            self.boost_value_weights[name] = weights
        achieved = expected_returns(counts,included,evs,self.boost_values,self.boost_value_weights)
        if any(abs(achieved[key]-target)>1e-9 for key,target in TARGETS.items()):
            raise ValueError('RTP calibration failed')
        self.rtp_calibration = {'targets':TARGETS,'analytic':achieved,'before_boost_calibration':before,
                                'source':SOURCES,'bonus_ev_by_boost':evs,'boost_inclusion_by_bonus':included,
                                'prior_boost_count_weights':prior_k,'prior_boost_value_weights':prior_values,
                                'fitted_mean_boost_count':sum(k*w for k,w in zip(self.boost_counts,self.boost_count_weights)),
                                'method':'exact bonus expectations and weighted-without-replacement inclusion; minimum-KL tilts of K and conditional boost values; no balance/bet feedback'}

    def _pick(self, items, weights):
        return self.rng.choices(items, weights=weights, k=1)[0]

    def _tag(self, result, **extra):
        return replace(result, metadata={**result.metadata, 'model_version': self.version,
                                        'approximate': True, **extra})

    def bonus(self, name, *, boost=1):
        WheelResult(1, name, boost)
        if name == 'HotSpot':
            grid = [r[:] for r in self.reference['hotspot']['board']]
            if self.rng.random() >= self.reference['hotspot']['two_peak_probability']:
                grid[4][4] = 50
            dr, dc = self.rng.randrange(12), self.rng.randrange(9)
            board = [grid[(r+dr)%12][(c+dc)%9] for r in range(12) for c in range(9)]
            row, col = self.rng.randrange(12), self.rng.randrange(9)
            area = [((row+r)%12)*9+(col+c)%9 for r in range(3) for c in range(3)]
            return self._tag(hot_spot(board, area, boost=boost),
                             approximation='reference template, uniform cyclic shift and wrapping 3x3 area on a torus')
        if name == 'BatteryCharger':
            index = self._pick(range(len(self.batteries)), self.battery_weights)
            batteries = self.batteries[index]
            outcomes = []
            for kind, _ in batteries[:-1]:
                color = 'green' if self.rng.random() < self.reference['battery']['green_probability'] else 'red'
                outcomes.append(color)
                if kind == 'Regular' and color == 'green':
                    break
            return self._tag(battery_charger(batteries, outcomes, boost=boost),
                             green_probability=.25,
                             approximation='whole empirical configs with unique Regular initial values, 3:1 red/green, minimum-KL EV calibration')
        if name == 'MonsterMash':
            index = self._pick(range(len(self.monsters)), self.monster_weights)
            return self._tag(monster_mash(self.monsters[index], boost=boost),
                             approximation='requested Regular 1..50 and gold 4/5/6; empirical type structures plus support completion, EV recalibrated')
        if name == 'StormBonus':
            index = self._pick(range(len(self.storm_profiles)), self.storm_weights)
            board, solutions = self.storm_boards[index]
            strikes = []
            for value, choices in zip(self.storm_profiles[index], solutions):
                factor = self._pick(STORM_FACTORS,self.storm_factor_probabilities[value])
                active = () if factor == 1 else ((2,3,5).index(factor),)
                strikes.append((self.rng.choice(choices), active))
            self.rng.shuffle(strikes)
            return self._tag(lightning_storm(board, (2, 3, 5), strikes, boost=boost),
                             approximation='joint empirical sums, fixed 400 top cell, synthetic subset decomposition, at most one categorical Global')
        if name == 'Fireball':
            drops = []
            while True:
                doubled = {i for i in range(149) if self.rng.random() < self.fireball_double_probability}
                if 0 < len(doubled) < 149:
                    break
            current = [None if i in doubled else self._pick(self.fireball_values, self.fireball_value_weights) for i in range(149)]
            multiplier = boost
            while True:
                index = self._pick(range(149), self.fireball_weights)
                drops.append(index)
                all_at_cap = all(v*multiplier >= 10000 for v in current if v is not None)
                if current[index] is not None or all_at_cap:
                    break
                multiplier *= 2
            return self._tag(fireball(current, drops, boost=boost), physics_blend=self.physics_blend,
                             double_count=len(doubled), outlier_count=sum(v is not None and v >= 100 for v in current),
                             approximation='new values and Double mask every round; rolling prior, EM outcome fit and EV calibration')
        raise ValueError('Unknown bonus')

    def draw(self):
        self.symbols = symbol_layout(rng=self.rng)
        labels = list(range(1,21))
        self.rng.shuffle(labels)
        self.number_order = tuple(labels)
        symbols = [None]*20
        for number,name in zip(labels,self.symbols):
            symbols[number-1] = name
        count = self._pick(self.boost_counts, self.boost_count_weights)
        available = list(range(20))
        boosted = set()
        for _ in range(count):
            index = self._pick(available, [self.boost_slot_weights[symbols[i]] for i in available])
            available.remove(index)
            boosted.add(index)
        assignments = tuple((name, self._pick(self.boost_values, self.boost_value_weights[name]) if i in boosted else 1)
                            for i, name in enumerate(symbols))
        wheel = spin_wheel(assignments, rng=self.rng)
        return wheel, self.bonus(wheel.bonus, boost=wheel.boost) if wheel.bonus else None, assignments

    def configuration(self):
        return {'version': self.version, 'status': 'explicit approximate model, not provider-certified',
                'payout_policy': 'effective stake times final multiplier; no separate return of stake, user confirmed',
                'training_before_utc': self.split, 'symbol_counts': SYMBOL_COUNTS,
                'bonus_caps':BONUS_CAPS,
                'feature_layout': self.symbols, 'feature_layout_policy': 'feature positions and number labels are shuffled after bets lock each round',
                'training_no_boost_ev_targets': self.targets,
                'boost_count_distribution': dict(zip(map(str, self.boost_counts), self.boost_count_weights)),
                'boost_count_policy': 'minimum-KL tilt of the empirical-mean maximum-entropy prior on 2..5; fitted to requested RTP, not observed K counts',
                'rtp_calibration':self.rtp_calibration,
                'boost_value_probabilities':self.boost_value_weights,
                'boost_values': self.boost_values, 'battery_green_probability': .25,
                'battery': {'training_configurations': len(self.batteries),
                            'source_configurations': self.battery_source_count,
                            'excluded_repeated_regular_values': self.battery_source_count-len(self.batteries),
                            'global_positions_1_based': dict(Counter(i+1 for b in self.batteries for i, (k, _) in enumerate(b) if k == 'Global')),
                            'multiple_low_2_to_10_count': sum(sum(k == 'Regular' and 2 <= v <= 10 for k,v in b) >= 2 for b in self.batteries),
                            'high_30_to_100_in_each_half_count': sum(all(any(k == 'Regular' and 30 <= v <= 100 for k,v in h) for h in (b[:5],b[5:])) for b in self.batteries),
                            'policy': 'resample complete training configurations with nine distinct Regular initial values; minimum-KL tilt to original training EV'},
                'storm': {'regular_top':400,'regulars':(400,30,50,200,15,20,100,10),'factors':STORM_FACTORS,
                          'conditional_factor_probabilities':self.storm_factor_probabilities,
                          'policy':'at most one Global per strike; categorical 1/2/3/5 fitted to unboosted training counts; fixed user-specified Regular board; subsets match joint empirical sums'},
                'monster': {'regular_range':(1,50),'gold_values':(4,5,6),
                            'policy':'observed reel-type structures recoded to requested support; 1% prior on support-completion templates; minimum-KL training EV calibration'},
                'hotspot_two_peak_probability': self.reference['hotspot']['two_peak_probability'],
                'fireball': {'reference_single_board_uniform_ev': self.fireball_reference_uniform_ev,
                             'variable_board_calibrated_ev': self.fireball_analytic_ev, 'physics_blend': self.physics_blend,
                             'physics_blend_status': 'assumption; changing values prevent identification of position weights from payouts alone',
                             'double_probability_prior': self.fireball_double_probability,
                             'expected_double_count': self.fireball_expected_doubles,
                             'regular_values': self.fireball_values, 'regular_value_weights': self.fireball_value_weights,
                             'initial_500_probability_per_regular':FIREBALL_500_PROBABILITY,
                             'trials': self.physics['trials'], 'landing_weights': self.fireball_weights},
                'limitations': ['Hot Spot EV is template-derived, not measured from complete historical boards',
                                'Storm board follows user specification; subset decompositions are constructed; one-Global support is observed, not a proof about all official rounds',
                                'boost count distribution and assignment correlations need full-wheel observations',
                                'Fireball physics is a 2-D prior fitted from one observed geometry, not a recovered 3-D engine',
                                'Monster Special uses user-confirmed multiplication; raw history semantics differ and weights are recalibrated']}
