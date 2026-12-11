"""Build the reproducible Fireball landing prior from the supplied video geometry."""
import argparse
import json
from pathlib import Path
from lightning_storm.physics import estimate_landings

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trials', type=int, default=5000)
    args = parser.parse_args()
    reference = json.loads((ROOT/'data/reference_boards.json').read_text(encoding='utf-8'))
    result = estimate_landings(reference['fireball']['rows'], trials=args.trials)
    (ROOT/'data/fireball_physics.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({k: result[k] for k in ('trials', 'fallback_captures', 'mean_steps')}, indent=2))


if __name__ == '__main__':
    main()
