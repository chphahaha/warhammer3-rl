"""Discover Steam libraries and save only this computer's game location."""
import argparse
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read_config(root=ROOT):
    path = root / 'config.local.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}


def library_paths(text):
    return [Path(p.replace('\\\\', '\\')) for p in re.findall(r'"path"\s+"([^"]+)"', text)]


def discover_games():
    roots = set()
    if os.name == 'nt':
        import winreg
        for hive, key, name in (
            (winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam', 'SteamPath'),
            (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node\Valve\Steam', 'InstallPath'),
        ):
            try:
                with winreg.OpenKey(hive, key) as handle:
                    roots.add(Path(winreg.QueryValueEx(handle, name)[0]))
            except OSError:
                pass
    for base in ('ProgramFiles(x86)', 'ProgramFiles'):
        if os.environ.get(base):
            roots.add(Path(os.environ[base]) / 'Steam')
    libraries = set(roots)
    for steam in roots:
        path = steam / 'steamapps/libraryfolders.vdf'
        if path.is_file():
            libraries.update(library_paths(path.read_text(encoding='utf-8', errors='replace')))
    games = {p / 'steamapps/common/Total War WARHAMMER III' for p in libraries}
    return sorted((p.resolve() for p in games if (p / 'Warhammer3.exe').is_file()), key=str)


def save_config(game_path, root=ROOT):
    game = Path(game_path).resolve()
    if not (game / 'Warhammer3.exe').is_file():
        raise ValueError('Expected a game directory containing Warhammer3.exe')
    config = {'schema_version': 1, 'game_path': str(game)}
    (root / 'config.local.json').write_text(json.dumps(config, indent=2), encoding='utf-8')
    runtime = root / 'runtime'
    runtime.mkdir(exist_ok=True)
    # Preserve deliberate choices when updating an existing deployment.
    if not (runtime / 'enabled.txt').exists():
        (runtime / 'enabled.txt').write_text('off\n', encoding='ascii')
        (runtime / 'stop.txt').write_text('Fresh installation; explicitly clear before use.\n', encoding='ascii')
    return config


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--game-path', type=Path)
    args = p.parse_args()
    game = args.game_path or read_config().get('game_path')
    if not game or not (Path(game) / 'Warhammer3.exe').is_file():
        if args.game_path:
            p.error('The supplied directory does not contain Warhammer3.exe')
        choices = discover_games()
        if len(choices) != 1:
            p.error(f'Found {len(choices)} installations. Specify --game-path explicitly. Candidates: {choices}')
        game = choices[0]
    print(json.dumps(save_config(game), indent=2))


if __name__ == '__main__':
    main()
