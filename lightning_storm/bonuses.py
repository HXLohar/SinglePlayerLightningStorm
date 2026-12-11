"""Public bonus arithmetic. Boards and event paths are explicit inputs, not guessed distributions.

These functions can be tested before a generative model is approved. Indices are
zero based; Hot Spot uses row-major indices on a 12-row, 9-column portrait board.
"""
from __future__ import annotations

from dataclasses import dataclass
from collections import Counter
from math import prod
from random import SystemRandom

from .core import SYMBOL_COUNTS, ResolvedRound, WheelResult, integer


def values(items, count, name, maximum=20000):
    items = tuple(items)
    if len(items) != count:
        raise ValueError(f'{name} requires {count} values')
    for value in items:
        integer(value, name, 1, maximum)
    return items


def boost_value(boost):
    return integer(boost, 'wheel boost', 1, 50)


@dataclass(frozen=True)
class BonusResult:
    bonus: str
    boost: int
    options: tuple[int, ...]
    events: tuple[dict, ...]
    metadata: dict

    @property
    def summary(self):
        return {'min': min(self.options), 'max': max(self.options), 'mean': sum(self.options)/len(self.options)}

    def resolved(self, wheel, choice=None):
        if wheel.bonus != self.bonus or wheel.boost != self.boost:
            raise ValueError('Bonus result belongs to a different wheel outcome')
        if choice is None and len(self.options) == 1:
            choice = 0
        if choice is not None:
            integer(choice, 'bonus choice', 0, len(self.options)-1)
        details = {'bonus': self.bonus, 'wheel_boost': self.boost, 'options': self.options,
                   'final_summary': self.summary, 'choice': choice,
                   'events': self.events, 'metadata': self.metadata}
        return ResolvedRound(wheel, self.options[choice] if choice is not None else None, details)


def hot_spot(board, doubled_cells, *, boost=1):
    """Apply boost and a supplied nine-cell block; no interpretation of source offsets is assumed."""
    board = values(board, 108, 'Hot Spot board', 10000)
    boost = boost_value(boost)
    cells = tuple(doubled_cells)
    for cell in cells:
        integer(cell, 'doubled cell', 0, 107)
    if len(cells) != 9 or len(set(cells)) != 9:
        raise ValueError('Exactly nine distinct doubled cells are required')
    # An explicit block may cross a board boundary. Offset-to-block decoding belongs to the reviewed model.
    blocks = ({((r+dr)%12)*9+(c+dc)%9 for dr in range(3) for dc in range(3)}
              for r in range(12) for c in range(9))
    if not any(set(cells) == block for block in blocks):
        raise ValueError('Doubled cells must form a 3 by 3 block')
    boosted = tuple(min(v*boost, 10000) for v in board)
    final = tuple(min(v*(2 if i in cells else 1), 10000) for i, v in enumerate(boosted))
    return BonusResult('HotSpot', boost, final, (
        {'step': 'wheel_boost', 'factor': boost, 'before': board, 'after': boosted, 'cap': 10000},
        {'step': 'double_area', 'cells': cells, 'factor': 2, 'before': boosted, 'after': final, 'cap': 10000}),
        {'rows': 12, 'columns': 9, 'base_board': board, 'doubled_cells': cells})


def lightning_storm(regulars, globals_, strikes, *, boost=1):
    regulars = values(regulars, 8, 'Storm Regular')
    globals_ = values(globals_, 3, 'Storm Global')
    boost = boost_value(boost)
    strikes = tuple(strikes)
    if len(strikes) != 3:
        raise ValueError('Storm requires three strikes')
    boosted = tuple(v*boost for v in regulars)
    events = [{'step': 'wheel_boost', 'factor': boost, 'before': regulars, 'after': boosted}]
    finals = []
    for index, (hits, global_indices) in enumerate(strikes):
        hits = tuple(hits)
        if not hits or len(set(hits)) != len(hits):
            raise ValueError('A strike needs distinct Regular hits')
        for hit in hits:
            integer(hit, 'Regular index', 0, 7)
        # Retain single-index callers while allowing multiple lit Global cells.
        if global_indices is None:
            global_indices = ()
        elif type(global_indices) is int:
            global_indices = (global_indices,)
        else:
            global_indices = tuple(global_indices)
        if len(set(global_indices)) != len(global_indices):
            raise ValueError('A Global cell cannot be hit twice in one strike')
        for global_index in global_indices:
            integer(global_index, 'Global index', 0, 2)
        factor = prod(globals_[i] for i in global_indices)
        total = sum(boosted[hit] for hit in hits)
        uncapped = total*factor
        final = min(uncapped, 20000)
        finals.append(final)
        events.append({'step': 'strike', 'index': index, 'regular_indices': hits,
                       'regular_values': tuple(boosted[hit] for hit in hits), 'sum': total,
                       'global_indices': global_indices, 'global_factor': factor,
                       'uncapped': uncapped, 'final': final, 'cap': 20000})
    return BonusResult('StormBonus', boost, tuple(finals), tuple(events),
                       {'regulars': regulars, 'globals': globals_})


def monster_mash(reels, *, boost=1):
    reels = tuple(tuple(r) for r in reels)
    if len(reels) != 3:
        raise ValueError('Monster Mash requires three reels')
    boost = boost_value(boost)
    for kind, value in reels:
        if kind not in ('Regular', 'Global', 'Special'):
            raise ValueError('Reels must be Regular, Global or Special')
        integer(value, 'reel multiplier', 1, 10000)
    if sum(kind == 'Special' for kind,_ in reels) > 2:
        raise ValueError('At most two Special reels are allowed')
    regulars = [value for kind, value in reels if kind == 'Regular']
    if not regulars:
        raise ValueError('An all-Global combination has no confirmed public rule')
    total = sum(regulars)*boost
    global_product = prod(value for kind, value in reels if kind in ('Global','Special'))
    uncapped = total*global_product
    final = min(uncapped, 10000)
    return BonusResult('MonsterMash', boost, (final,), (
        {'step': 'decoded_reels', 'reels': reels,
         'special_policy': 'Special and Global multiply the sum of Regular values'},
        {'step': 'regular_sum', 'values': regulars, 'sum': sum(regulars)},
        {'step': 'wheel_boost', 'factor': boost, 'regular_total': total},
        {'step': 'global_product', 'factor': global_product, 'uncapped': uncapped, 'final': final, 'cap': 10000}),
        {'reels': reels})


def battery_charger(batteries, outcomes, *, boost=1):
    batteries = tuple(tuple(b) for b in batteries)
    if len(batteries) != 10 or sum(kind == 'Global' for kind, _ in batteries) != 1:
        raise ValueError('Battery Charger requires nine Regular batteries and one Global')
    boost = boost_value(boost)
    for kind, value in batteries:
        if kind not in ('Regular', 'Global') or (kind == 'Global' and value != 2):
            raise ValueError('Invalid battery type or Global multiplier')
        integer(value, 'battery value', 1, 10000)
    outcomes = tuple(outcomes)
    if any(color not in ('red', 'green') for color in outcomes):
        raise ValueError('Wheel outcomes must be red or green')
    current = [min(value*boost, 10000) if kind == 'Regular' else value for kind, value in batteries]
    events = [{'step': 'wheel_boost', 'factor': boost, 'after': tuple(current), 'cap': 10000}]
    used = 0
    for index, (kind, _) in enumerate(batteries):
        if index == 9:
            if used != len(outcomes):
                raise ValueError('Unused wheel outcomes after the automatic final battery')
            events.append({'step': 'automatic_last_battery', 'index': index, 'kind': kind, 'final': current[index]})
            final = current[index]
            break
        if used >= len(outcomes):
            raise ValueError('Battery event path is incomplete')
        color = outcomes[used]
        used += 1
        events.append({'step': 'battery', 'index': index, 'kind': kind, 'color': color, 'value': current[index]})
        if color == 'red':
            continue
        if kind == 'Global':
            for following in range(index+1, 10):
                current[following] = min(current[following]*2, 10000)
            events.append({'step': 'global_double', 'index': index, 'factor': 2, 'after': tuple(current), 'cap': 10000})
        else:
            if used != len(outcomes):
                raise ValueError('Unused wheel outcomes after a winning Regular battery')
            final = current[index]
            break
    return BonusResult('BatteryCharger', boost, (final,), tuple(events), {'batteries': batteries, 'outcomes': outcomes})


def fireball(pockets, drops, *, boost=1):
    """None denotes Double. Supply the physical pocket values and complete landing path."""
    pockets = tuple(pockets)
    if len(pockets) != 149 or all(v is None for v in pockets):
        raise ValueError('Fireball requires 149 pockets with at least one Regular')
    boost = boost_value(boost)
    for value in pockets:
        if value is not None:
            integer(value, 'pocket multiplier', 1, 10000)
    current = [min(value*boost, 10000) if value is not None else None for value in pockets]
    drops = tuple(drops)
    if not drops:
        raise ValueError('Fireball requires a landing path')
    events = [{'step': 'wheel_boost', 'factor': boost, 'after': tuple(current), 'cap': 10000}]
    for attempt, index in enumerate(drops):
        integer(index, 'pocket index', 0, 148)
        if all(value == 10000 for value in current if value is not None) and any(v is None for v in current):
            current = [10000]*149
            events.append({'step': 'replace_doubles_at_cap', 'after': tuple(current)})
        if current[index] is None:
            current = [min(value*2, 10000) if value is not None else None for value in current]
            events.append({'step': 'double', 'pocket': index, 'after': tuple(current), 'cap': 10000})
        else:
            if attempt != len(drops)-1:
                raise ValueError('Unused drops after a Regular landing')
            final = current[index]
            events.append({'step': 'regular_landing', 'pocket': index, 'final': final})
            break
    else:
        raise ValueError('Fireball landing path is incomplete')
    return BonusResult('Fireball', boost, (final,), tuple(events), {'pockets': pockets, 'drops': drops})


def symbol_layout(*, rng=None):
    """Uniformly shuffle fixed counts, rejecting equal neighbors around the numbered ring."""
    symbols = [bonus for bonus, count in SYMBOL_COUNTS.items() if bonus != 'Leaf' for _ in range(count)]
    rng = rng or SystemRandom()
    while True:
        rng.shuffle(symbols)
        if all(symbols[i] != symbols[i-1] for i in range(len(symbols))):
            break
    return tuple(symbols)


def spin_wheel(assignments, *, rng=None):
    """Uniform physical sectors; all twenty (bonus, boost) assignments must be supplied."""
    assignments = tuple(assignments)
    if len(assignments) != 20:
        raise ValueError('Twenty numbered sector assignments are required')
    for number, (bonus, boost) in enumerate(assignments, 1):
        WheelResult(number, bonus, boost)
    if Counter(bonus for bonus, _ in assignments) != {k: v for k, v in SYMBOL_COUNTS.items() if k != 'Leaf'}:
        raise ValueError('Numbered symbols must have fixed counts 6/5/4/4/1')
    if not any(boost > 1 for _, boost in assignments):
        raise ValueError('A complete wheel assignment needs at least one boosted number')
    sector = (rng or SystemRandom()).randrange(39)
    if sector < 19:
        return WheelResult()
    number = sector-18
    bonus, boost = assignments[number-1]
    return WheelResult(number, bonus, boost)
