"""Analytic expectations and boost calibration; never reads a player's bets or balance."""
from collections import defaultdict
from math import comb, exp

TARGETS = {'numbers':.9513,'storm_chaser':.9512,'x_chaser':.9513}
SOURCES = {
    'requested':'https://livecasinodata.com/games/lightning-storm/rtp',
    'published_rules':'https://assets.lotoquebec.com/ressources/assets/v3/assets/blt8296e79a7001648c/bltbfd23ddc1131401b/681e39145c0fad54d95dac98/Lightning_Storm_EN.pdf',
    'checked_on':'2026-12-10',
}


def double_mass_moments(weights, probability, order):
    """Exact moments of the random Double landing mass, excluding empty/all-Double masks."""
    moments = [1.]+[0.]*order
    for weight in weights:
        moments = [(1-probability)*moments[k]+probability*sum(comb(k,j)*weight**(k-j)*moments[j] for j in range(k+1))
                   for k in range(order+1)]
    empty, full = (1-probability)**len(weights), probability**len(weights)
    return [1.]+[(value-full)/(1-empty-full) for value in moments[1:]]


def value_distribution(value, moments, cap=10000):
    result = {}
    power = 0
    while value < cap:
        result[value] = moments[power]-moments[power+1]
        power += 1
        value *= 2
    result[cap] = moments[power]
    return result


def boost_probabilities(counts, slot_weights, maximum=5):
    """Exact per-symbol inclusion probabilities for weighted sampling without replacement."""
    names = tuple(counts)
    states = {(0,)*len(names):1.}
    result = {}
    for step in range(1,maximum+1):
        following = defaultdict(float)
        for selected, probability in states.items():
            remaining = [(counts[name]-selected[i])*slot_weights[name] for i,name in enumerate(names)]
            total = sum(remaining)
            for i,weight in enumerate(remaining):
                if weight:
                    updated = list(selected)
                    updated[i] += 1
                    following[tuple(updated)] += probability*weight/total
        states = following
        result[step] = {name:sum(probability*selected[i] for selected,probability in states.items())/counts[name]
                        for i,name in enumerate(names)}
    return result


def common_tilt(utilities, priors, group_weights, target):
    """One minimum-KL exponential tilt shared by several conditional boost tables."""
    lower = sum(w*min(u) for w,u in zip(group_weights,utilities))
    upper = sum(w*max(u) for w,u in zip(group_weights,utilities))
    if not lower < target < upper:
        raise ValueError('RTP target is outside boost support')
    scale = max(max(u) for u in utilities)
    def tables(parameter):
        rows = [[p*exp(parameter*v/scale) for p,v in zip(prior,u)] for prior,u in zip(priors,utilities)]
        return [[p/sum(row) for p in row] for row in rows]
    low,high = -100.,100.
    for _ in range(80):
        middle = (low+high)/2
        mean = sum(group*sum(p*v for p,v in zip(row,u)) for group,row,u in zip(group_weights,tables(middle),utilities))
        if mean < target:
            low = middle
        else:
            high = middle
    return tables((low+high)/2)


def expected_returns(counts, included, evs, boosts, boost_weights):
    overall, boosted = {},{}
    for name,count in counts.items():
        weights = boost_weights[name]
        boosted[name] = sum(w*evs[name][boost] for w,boost in zip(weights,boosts))/sum(weights)
        overall[name] = (1-included[name])*evs[name][1]+included[name]*boosted[name]
    numbers = sum(counts[name]*overall[name] for name in counts)/780
    storm = overall['StormBonus']/(39*2.7)
    x = sum(counts[name]*included[name]*boosted[name] for name in counts)/(39*7.8)
    return {'numbers':numbers,'storm_chaser':storm,'x_chaser':x,
            'full_cover':(20*numbers+2.7*storm+7.8*x)/30.5,
            'per_number':{str(number):numbers for number in range(1,21)},
            'conditional_number_rtp_if_feature_were_known':{name:value/39 for name,value in overall.items()}}
