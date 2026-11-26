"""Read-only replay observation collector. It does not infer expert action labels."""
import argparse
import hashlib
import json
import time
from pathlib import Path

from bridge import Bridge, ROOT


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--source',type=Path,required=True,help='The replay manually selected in the game')
    p.add_argument('--expert-alliance',type=int,choices=[1,2],required=True)
    p.add_argument('--expert-name',default='')
    p.add_argument('--interval-ms',type=int,default=500)
    p.add_argument('--max-wall-seconds',type=int,default=3600)
    args=p.parse_args()
    if not args.source.is_file() or args.source.suffix.lower()!='.replay':
        p.error('--source must name an existing .replay file')
    if args.interval_ms<100 or args.max_wall_seconds<1:
        p.error('Invalid capture interval or wall-clock limit')
    if (ROOT/'runtime/stop.txt').exists():
        raise SystemExit('Clear runtime/stop.txt before starting a recording')
    digest=hashlib.sha256(args.source.read_bytes()).hexdigest()
    bridge=Bridge(timeout=30)
    print('Waiting for the selected replay in observe mode...',flush=True)
    state=bridge.wait(lambda s:s['mode']=='observe' and s.get('replay') is True)
    if state['battle_type'] not in ('land_normal','conquest'):
        raise SystemExit('The demonstration curriculum expects a land or conquest battle')
    folder=ROOT/'demonstrations'/f"{digest[:12]}-{time.strftime('%Y%m%d-%H%M%S')}"
    folder.mkdir(parents=True,exist_ok=False)
    metadata={'source_name':args.source.name,'source_sha256':digest,'expert_alliance':args.expert_alliance,
              'expert_name':args.expert_name,'session':state['session'],'battle_type':state['battle_type'],
              'interval_ms':args.interval_ms,'action_labels_available':False,
              'loaded_replay_identity':'user-selected; verify the selected file in the game UI',
              'status':'recording','frames':0}
    start=time.monotonic()
    last_ms=-100000
    try:
        with (folder/'states.jsonl').open('w',encoding='utf-8') as output:
            while time.monotonic()-start<args.max_wall_seconds:
                if (ROOT/'runtime/stop.txt').exists():
                    metadata['status']='stopped'
                    break
                state=bridge.wait()
                if state['session']!=metadata['session'] or state['mode']!='observe' or not state.get('replay'):
                    metadata['status']='replay_changed'
                    break
                final=state['phase']=='Complete'
                if state['time_ms']-last_ms>=args.interval_ms or final:
                    output.write(json.dumps(state)+'\n')
                    output.flush()
                    last_ms=state['time_ms']
                    metadata['frames']+=1
                if final:
                    metadata['status']='complete'
                    break
                time.sleep(.05)
            else:
                metadata['status']='wall_time_limit'
    except BaseException as exc:
        metadata.update(status='interrupted',error=repr(exc))
        raise
    finally:
        metadata['wall_seconds']=time.monotonic()-start
        (folder/'metadata.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(metadata,ensure_ascii=False),flush=True)


if __name__=='__main__':
    main()
