"""Run rule fixtures or the explicitly approximate offline research model."""
import argparse
import json

from random import Random
from .core import Bets, ResolvedRound, Session, WheelResult, read_session
from .bonuses import battery_charger, fireball, hot_spot, lightning_storm, monster_mash


def demo(directory):
    board = [3]*108
    board[10] = 100
    area = [r*9+c for r in range(3) for c in range(3)]
    cases = [
        (battery_charger([('Global', 2)]+[('Regular', v) for v in [5, 10, 15, 20, 25, 30, 40, 50, 100]], ['green', 'green']), None),
        (monster_mash([('Regular', 10), ('Global', 5), ('Regular', 5)]), None),
        (fireball([None]+[15]*148, [0, 1]), None),
        (hot_spot(board, area), 10),
        (lightning_storm([100, 15, 25, 5, 10, 20, 30, 50], [3, 2, 5], [([0], 0), ([1], 1), ([1, 2], 2)]), 2),
    ]
    records = []
    with Session(directory, model_version='demonstration-fixtures-not-random') as session:
        for index, (bonus, choice) in enumerate(cases):
            wheel = WheelResult(index+1, bonus.bonus, bonus.boost)
            record = session.record_round(f'demo-{index}', Bets.full(), bonus.resolved(wheel, choice))
            records.append({'bonus': bonus.bonus, 'final_summary': bonus.summary,
                            'choice': record['payload']['result']['details']['choice'],
                            **{k: record[k] for k in ('total_bet', 'payout', 'payout_base_units', 'payout_total_bet_multiple', 'net', 'balance_after')}})
        path = session.path
    read_session(path)  # Independently reconcile the saved ledger before reporting success.
    print(json.dumps({'mode': 'deterministic-rule-demo',
                      'save': str(path), 'rounds': records}, ensure_ascii=False, indent=2))
    return path


def sample(directory, rounds, seed=None):
    from .model import ApproximateModel
    model = ApproximateModel(seed=seed)
    choice_rng = Random(seed)
    records = []
    bets = Bets.full()
    with Session(directory, model_version=model.version) as session:
        for index in range(rounds):
            if session.balance < bets.cost:
                break
            wheel, bonus, assignments = model.draw()
            # A separate stream preselects the player's choice; no revealed maximum selection.
            choice = choice_rng.randrange(len(bonus.options)) if bonus else None
            result = bonus.resolved(wheel, choice) if bonus else ResolvedRound(wheel)
            result.details['wheel_assignments'] = assignments
            result.details['wheel_number_order'] = model.number_order
            result.details['wheel_sector'] = 2*model.number_order.index(wheel.number) if wheel.number else choice_rng.randrange(19)*2+1
            if index == 0:
                result.details['model_configuration'] = model.configuration()
                result.details['seed'] = seed
            record = session.record_round(f'sample-{index}', bets, result)
            records.append({'wheel': {'number': wheel.number, 'bonus': wheel.bonus, 'boost': wheel.boost},
                            'final_summary': bonus.summary if bonus else None,
                            **{k: record[k] for k in ('total_bet', 'payout', 'payout_base_units', 'payout_total_bet_multiple', 'balance_after')}})
        path = session.path
    read_session(path)
    print(json.dumps({'mode': 'approximate-model; uniform preselected choices; full-cover bets',
                      'model_version': model.version, 'save': str(path), 'rounds': records,
                      'stopped_for_insufficient_balance': len(records) < rounds}, ensure_ascii=False, indent=2))
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--demo', action='store_true', help='Run five explicitly labelled deterministic bonus fixtures')
    modes.add_argument('--sample', type=int, metavar='ROUNDS', help='Sample the approximate model using full-cover bets')
    parser.add_argument('--seed', type=int, help='Reproducible model and preselected-choice seed')
    parser.add_argument('--save-dir', default='saves', help='Directory for a new review-only session save')
    args = parser.parse_args()
    if args.demo:
        demo(args.save_dir)
    elif args.sample is not None:
        if args.sample < 1:
            parser.error('--sample must be positive')
        sample(args.save_dir, args.sample, args.seed)
    else:
        from .app import run
        run(args.save_dir, seed=args.seed)


if __name__ == '__main__':
    main()
