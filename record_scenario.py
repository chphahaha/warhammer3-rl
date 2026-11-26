"""Bind a UI-confirmed map to the current real-game roster on this computer."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from bridge import Bridge, ROOT


def main(args):
    state = Bridge().wait(timeout=5)
    if (state['battle_type'] != 'conquest' or state['replay'] or
            state['multiplayer'] or state['phase'] != 'Deployment'):
        raise ValueError('Open a single-player conquest battle and remain in Deployment')
    scenario = {
        'mode': 'conquest', 'map': args.confirm_map, 'map_zh': '冰川湖',
        'verified_in_game_ui': True,
        'verification_method': 'Operator confirmed the map in game UI via --confirm-map',
        'verified_utc': datetime.now(timezone.utc).isoformat(),
        'difficulty': args.difficulty, 'unit_size': args.unit_size,
        'game_version': args.game_version, 'opponent': 'built-in AI',
        'roster': sorted((u['alliance'], u['army'], u['key']) for u in state['units']),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(scenario, ensure_ascii=False, indent=2), encoding='utf-8')
    print(args.output)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--confirm-map', required=True, choices=['Glacial Lake'],
                   help='Only pass after visually verifying Glacial Lake in the game map selector')
    p.add_argument('--difficulty', required=True, help='Difficulty verified in game UI')
    p.add_argument('--unit-size', required=True, help='Unit size verified in game UI')
    p.add_argument('--game-version', default='not recorded')
    p.add_argument('--output', type=Path, default=ROOT/'runtime/scenario-glacial-lake.json')
    main(p.parse_args())
