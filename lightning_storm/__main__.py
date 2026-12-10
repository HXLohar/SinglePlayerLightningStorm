"""Run explicit rule fixtures; this is not an approved random casino model."""
import argparse
import json

from .core import Bets, Session, WheelResult, read_session
from .bonuses import battery_charger, fireball, hot_spot, lightning_storm, monster_mash


def demo(directory):
    board = [3]*108
    board[13] = 100
    area = [r*12+c for r in range(3) for c in range(3)]
    cases = [
        (battery_charger([('Global', 2)]+[('Regular', v) for v in [5, 10, 15, 20, 25, 30, 40, 50, 100]], ['green', 'green']), None),
        (monster_mash([('Regular', 10), ('Global', 5), ('Regular', 5)]), None),
        (fireball([None]+[15]*148, [0, 1]), None),
        (hot_spot(board, area), 13),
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
    print(json.dumps({'mode': 'deterministic-rule-demo; random model awaits review',
                      'save': str(path), 'rounds': records}, ensure_ascii=False, indent=2))
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--demo', action='store_true', help='Run five explicitly labelled deterministic bonus fixtures')
    parser.add_argument('--save-dir', default='saves', help='Directory for a new review-only session save')
    args = parser.parse_args()
    if args.demo:
        demo(args.save_dir)
    else:
        parser.print_help()


if __name__ == '__main__':
    main()
