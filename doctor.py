"""Offline deployment checks; does not launch, pause, or command the game."""
import argparse
import hashlib
import importlib.metadata
import json
import platform
import re
import sys

from configure import ROOT, read_config
from build_mod import rendered_source, pack_bytes, PACK_NAME, LOOSE_NAME


def check(no_game=False, root=ROOT):
    checks = []
    def record(name, ok, detail):
        checks.append({'check': name, 'ok': bool(ok), 'detail': str(detail)})
    record('Python 3.12', sys.version_info[:2] == (3, 12), sys.version.split()[0])
    record('64-bit Windows', sys.platform == 'win32' and sys.maxsize > 2**32, platform.platform())
    for line in (root / 'requirements.lock.txt').read_text().splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        name, expected = line.strip().split('==')
        try:
            actual = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            actual = 'missing'
        record(name, actual.split('+')[0] == expected.split('+')[0], actual)
    manifest = json.loads((root / 'models/baseline.json').read_text())
    model = root / manifest['file']
    actual_hash = hashlib.sha256(model.read_bytes()).hexdigest() if model.is_file() else 'missing'
    record('Baseline checkpoint SHA-256', actual_hash == manifest['sha256'], actual_hash)
    selected=root/'models/manifest.json'
    if selected.is_file():
        for item in json.loads(selected.read_text(encoding='utf-8'))['files']:
            path=(root/item['file']).resolve()
            valid=path.is_relative_to((root/'models').resolve()) and path.is_file()
            actual=hashlib.sha256(path.read_bytes()).hexdigest() if valid else 'missing or invalid path'
            record('Selected artifact: '+item['file'],actual==item['sha256'],actual)
    if not no_game:
        from pathlib import Path
        config = read_config(root)
        game = Path(config.get('game_path', 'missing-game-path'))
        record('Warhammer III', (game / 'Warhammer3.exe').is_file(), game)
        for name, expected in ((LOOSE_NAME, rendered_source(root)), ('data/' + PACK_NAME, pack_bytes(rendered_source(root)))):
            target = game / name
            record('Installed bridge: ' + target.name, target.is_file() and target.read_bytes() == expected, target)
        mode_file = root / 'runtime/enabled.txt'
        mode = mode_file.read_text().strip() if mode_file.exists() else 'missing'
        record('Bridge mode', mode in ('off', 'observe', 'train', 'play'), mode)
    return {'ok': all(c['ok'] for c in checks), 'checks': checks,
            'game_checks_skipped': no_game, 'live_game_connection_tested': False}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--no-game', action='store_true', help='For a development or CI computer without the game')
    args = p.parse_args()
    result = check(args.no_game)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['ok'] else 1)


if __name__ == '__main__':
    main()
