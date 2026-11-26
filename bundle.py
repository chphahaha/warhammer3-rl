"""Build source + selected checkpoints, excluding machine state and credentials."""
import argparse
import hashlib
import json
import zipfile
from pathlib import Path

from configure import ROOT

TOP_FILES = {
    '.gitignore', '.gitattributes', '.python-version', 'VERSION', 'AGENTS.md',
    'README.md', 'README.txt', 'STATUS.json', 'requirements.lock.txt',
}
TREES = {'mod', 'tests', 'docs', '.github'}
EXCLUDED_PARTS = {'__pycache__', '.pytest_cache'}
MODEL_FILES = {'models/baseline.json', 'models/land-baseline-002.zip'}


def source_files(root=ROOT):
    for path in sorted(root.iterdir()):
        if path.is_file() and (path.name in TOP_FILES or path.suffix in ('.py', '.ps1')):
            yield path
    for tree in sorted(TREES):
        folder = root / tree
        if folder.is_dir():
            for path in sorted(folder.rglob('*')):
                if path.is_file() and not EXCLUDED_PARTS.intersection(path.relative_to(root).parts):
                    yield path
    for name in sorted(MODEL_FILES):
        yield root / name
    manifest_path=root/'models/manifest.json'
    if manifest_path.is_file():
        yield manifest_path
        manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
        for item in manifest['files']:
            path=(root/item['file']).resolve()
            if not path.is_relative_to((root/'models').resolve()):
                raise ValueError('A selected model file must stay inside models/')
            if item['file'] not in MODEL_FILES:
                yield path


def build_bundle(output=None, root=ROOT):
    version = (root / 'VERSION').read_text().strip()
    output = Path(output) if output else root / 'dist' / f'warhammer3-rl-{version}-windows.zip'
    output.parent.mkdir(parents=True, exist_ok=True)
    checksums = {}
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for path in source_files(root):
            name = path.relative_to(root).as_posix()
            data = path.read_bytes()
            checksums[name] = hashlib.sha256(data).hexdigest()
            archive.writestr('warhammer3-rl/' + name, data)
        archive.writestr('warhammer3-rl/CONTENTS.sha256.json', json.dumps(checksums, indent=2))
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    output.with_suffix(output.suffix + '.sha256').write_text(f'{digest}  {output.name}\n', encoding='ascii')
    return output


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path)
    args = p.parse_args()
    print(build_bundle(args.output))
