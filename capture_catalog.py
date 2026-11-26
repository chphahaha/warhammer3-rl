"""Bind an observed replay session to a source file and archive completed captures."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path

from bridge import Bridge, ROOT

CATALOG = ROOT / 'demonstrations/replay-manifest.jsonl'
INVENTORY = ROOT / 'demonstrations/inventory.json'


def inventory(folder):
    result=[]
    for path in sorted(folder.glob('*.replay')):
        if path.stem.casefold() in ('autosave','自动保存'):
            continue
        data=path.read_bytes()
        result.append({'name':path.name,'source':str(path.resolve()),'bytes':len(data),
                       'sha256':hashlib.sha256(data).hexdigest()})
    INVENTORY.parent.mkdir(exist_ok=True)
    INVENTORY.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return result


def entries():
    return [json.loads(x) for x in CATALOG.read_text(encoding='utf-8').splitlines()] if CATALOG.exists() else []


def write(items):
    CATALOG.parent.mkdir(exist_ok=True)
    temp=CATALOG.with_suffix('.tmp')
    temp.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in items),encoding='utf-8')
    temp.replace(CATALOG)


def bind(prefix):
    source_inventory=INVENTORY if INVENTORY.exists() else ROOT/'demonstrations/inventory-20261126.json'
    files=json.loads(source_inventory.read_text(encoding='utf-8'))
    matches=[x for x in files if x['name'].startswith(prefix)]
    if len(matches)!=1:
        raise ValueError('Replay prefix must identify exactly one inventory entry')
    item=matches[0]
    state=Bridge().read()
    if state['mode']!='observe' or not state['replay']:
        raise ValueError('Load the selected replay in observe mode first')
    source=Path(item['source']).read_bytes()
    if hashlib.sha256(source).hexdigest()!=item['sha256']:
        raise ValueError('Source replay changed after inventory')
    missing=[u['key'] for u in state['units'] if u['key'].encode() not in source]
    if missing:
        raise ValueError(f'Observed roster does not match the selected replay: {missing}')
    items=entries()
    if any(x['session']==state['session'] for x in items):
        raise ValueError('This game session has already been catalogued')
    path=ROOT/'runtime'/('replay_'+state['session']+'.jsonl')
    if not path.exists():
        raise ValueError('The in-game recorder did not start')
    row={'source_name':item['name'],'source_sha256':item['sha256'],'session':state['session'],
         'capture_path':path.relative_to(ROOT).as_posix(),'source_verified_in_ui':True,
         'roster_matches_replay_string_table':True,'learn_alliances':[1,2],
         'battle_type':state['battle_type'],'status':'recording'}
    items.append(row)
    write(items)
    return row


def finalize(ui_ended_session=None):
    items=entries()
    for item in items:
        if item.get('status')=='complete':
            continue
        path=ROOT/item['capture_path']
        rows=[json.loads(x) for x in path.read_text(encoding='utf-8').splitlines()]
        decided=bool(rows and rows[-1]['terminal'] and rows[-1]['phase']=='Complete')
        ui_ended=item['session']==ui_ended_session
        if not rows or not (decided or ui_ended):
            continue
        if any(b['time_ms']<a['time_ms'] for a,b in zip(rows,rows[1:])):
            raise ValueError('Nonmonotonic capture')
        folder=ROOT/'demonstrations'/item['source_sha256'][:12]
        folder.mkdir(exist_ok=True)
        dest=folder/'states.jsonl.gz'
        with gzip.open(dest,'wb') as f:
            f.write(path.read_bytes())
        events=ROOT/'runtime'/('events_'+item['session']+'.jsonl')
        if events.exists():
            (folder/'events.jsonl').write_bytes(events.read_bytes())
        item.update(status='complete',frames=len(rows),first_ms=rows[0]['time_ms'],last_ms=rows[-1]['time_ms'],
                    winner=rows[-1]['winner'] if rows[-1]['terminal'] else None,
                    end_evidence='engine_complete' if decided else 'replay_end_dialog_observed',
                    archive=dest.relative_to(ROOT).as_posix(),
                    capture_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                    command_events=sum(1 for _ in events.open()) if events.exists() else 0)
        (folder/'metadata.json').write_text(json.dumps(item,ensure_ascii=False,indent=2),encoding='utf-8')
    write(items)
    return [{k:x.get(k) for k in ('source_name','status','frames','last_ms','winner','command_events')} for x in items]


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('operation',choices=['inventory','bind','finalize','status'])
    p.add_argument('--prefix')
    p.add_argument('--ui-ended-session')
    p.add_argument('--replays',type=Path,default=Path(os.environ.get('APPDATA','.'))/'The Creative Assembly/Warhammer3/replays')
    a=p.parse_args()
    result=inventory(a.replays) if a.operation=='inventory' else bind(a.prefix) if a.operation=='bind' else finalize(a.ui_ended_session) if a.operation=='finalize' else entries()
    print(json.dumps(result,ensure_ascii=False,indent=2))
