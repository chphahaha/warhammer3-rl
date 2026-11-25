"""Build a machine-specific bridge and install only files owned by this project."""
import argparse
import hashlib
import json
import struct
from pathlib import Path

from configure import ROOT, read_config

PACK_NAME = 'codex_private_rl_bridge.pack'
LOOSE_NAME = 'data/script/battle/mod/codex_private_rl_bridge.lua'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def rendered_source(root=ROOT):
    # The template surrounds the path with a Lua string literal.
    runtime = (root.resolve() / 'runtime').as_posix()
    escaped = runtime.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n').replace('\r', '\\r')
    return (root / 'mod/codex_private_rl_bridge.lua').read_text(encoding='utf-8').replace('__RUNTIME_ROOT__', escaped).encode('utf-8')


def pack_bytes(payload):
    name = b'script\\battle\\mod\\codex_private_rl_bridge.lua\0'
    index = struct.pack('<IB', len(payload), 0) + name
    return struct.pack('<4s6I', b'PFH5', 4, 0, 0, 1, len(index), 0) + index + payload


def build(root=ROOT):
    (root / 'runtime').mkdir(exist_ok=True)
    dest = root / PACK_NAME
    dest.write_bytes(pack_bytes(rendered_source(root)))
    return dest


def install(game_path, root=ROOT, loose_only=False):
    game = Path(game_path).resolve()
    if not (game / 'Warhammer3.exe').is_file():
        raise ValueError('Not a Warhammer III game directory')
    manifest = root / 'install.json'
    old = json.loads(manifest.read_text(encoding='utf-8')) if manifest.exists() else {}
    payload = rendered_source(root)
    pack = pack_bytes(payload)
    targets = [(game / LOOSE_NAME, payload, 'loose_target', 'loose_sha256')]
    if not loose_only:
        targets.append((game / 'data' / PACK_NAME, pack, 'target', 'sha256'))
    # Validate every target before changing any game file.
    for target, content, _, hash_key in targets:
        if target.exists() and digest(target.read_bytes()) not in (old.get(hash_key), digest(content)):
            raise ValueError(f'Existing file differs from the previously installed build: {target}')
    build(root)
    for target, content, path_key, hash_key in targets:
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(target.suffix + '.tmp')
        temp.write_bytes(content)
        temp.replace(target)
        old.update({path_key: str(target), hash_key: digest(content)})
    manifest.write_text(json.dumps(old, indent=2), encoding='utf-8')
    return root / PACK_NAME


def main():
    p = argparse.ArgumentParser()
    choice = p.add_mutually_exclusive_group()
    choice.add_argument('--install', type=Path)
    choice.add_argument('--install-configured', action='store_true')
    p.add_argument('--loose-only', action='store_true')
    args = p.parse_args()
    game = args.install or (read_config().get('game_path') if args.install_configured else None)
    if args.install_configured and not game:
        p.error('Run configure.py --game-path first')
    print(install(game, loose_only=args.loose_only) if game else build())


if __name__ == '__main__':
    main()
