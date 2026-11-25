"""Deployment contracts: relocation, ownership and portable packaging."""
import json
import shutil
import struct
import sys
import zipfile
from pathlib import Path

import pytest
from lupa.lua51 import LuaRuntime

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from configure import ROOT, save_config, library_paths
from build_mod import install, build, rendered_source, PACK_NAME, LOOSE_NAME
from bundle import build_bundle


def project_at(path):
    path.mkdir(parents=True)
    shutil.copytree(ROOT / 'mod', path / 'mod')
    return path


def game_at(path):
    path.mkdir()
    (path / 'Warhammer3.exe').write_bytes(b'test stub; never launched')
    return path


def test_new_install_is_disabled_and_existing_choice_survives(tmp_path):
    project = project_at(tmp_path / 'project')
    game = game_at(tmp_path / 'game')
    save_config(game, project)
    assert (project / 'runtime/enabled.txt').read_text().strip() == 'off'
    assert (project / 'runtime/stop.txt').exists()
    (project / 'runtime/enabled.txt').write_text('observe\n')
    save_config(game, project)
    assert (project / 'runtime/enabled.txt').read_text().strip() == 'observe'


def test_steam_library_paths():
    assert str(library_paths('"path" "D:\\\\Steam Library"')[0]) == r'D:\Steam Library'


def test_mod_relocation_and_pack_contents(tmp_path):
    project = project_at(tmp_path / 'portable folder')
    game = game_at(tmp_path / 'game')
    install(game, project)
    loose = (game / LOOSE_NAME).read_bytes()
    assert str((project / 'runtime').as_posix()).encode() in loose
    packed = (game / 'data' / PACK_NAME).read_bytes()
    magic, flags, _, _, count, index_size, _ = struct.unpack('<4s6I', packed[:28])
    assert (magic, flags, count) == (b'PFH5', 4, 1)
    assert packed[28 + index_size:] == loose
    install(game, project)  # Repeat installation is safe.
    moved = tmp_path / 'relocated'
    shutil.copytree(project, moved)
    install(game, moved)
    assert moved.as_posix().encode() in (game / LOOSE_NAME).read_bytes()


def test_untracked_mod_changes_are_not_overwritten(tmp_path):
    project = project_at(tmp_path / 'project')
    game = game_at(tmp_path / 'game')
    install(game, project)
    pack = game / 'data' / PACK_NAME
    before = pack.read_bytes()
    loose = game / LOOSE_NAME
    loose.write_bytes(b'user modified file')
    with pytest.raises(ValueError, match='differs'):
        install(game, project)
    assert loose.read_bytes() == b'user modified file'
    assert pack.read_bytes() == before


def test_template_path_compiles_as_lua(tmp_path):
    project = project_at(tmp_path / 'portable folder')
    source = rendered_source(project).decode()
    root_declaration = next(line for line in source.splitlines() if line.startswith('local ROOT ='))
    assert LuaRuntime().execute(root_declaration + '\nreturn ROOT') == (project / 'runtime').as_posix() + '/'


def test_bundle_omits_machine_state_and_is_self_contained(tmp_path):
    result = build_bundle(tmp_path / 'bundle.zip')
    with zipfile.ZipFile(result) as archive:
        names = {name.removeprefix('warhammer3-rl/') for name in archive.namelist()}
        assert {'setup.ps1', 'run.ps1', 'tests/fixtures/smoke_move.json', 'models/land-baseline-002.zip'} <= names
        assert not any(name.startswith(('runtime/', 'runs/', '.venv/', '.tools/')) for name in names)
        assert not {'install.json', 'config.local.json'} & names
        hashes = json.loads(archive.read('warhammer3-rl/CONTENTS.sha256.json'))
        import hashlib
        for name, expected in hashes.items():
            assert hashlib.sha256(archive.read('warhammer3-rl/' + name)).hexdigest() == expected
