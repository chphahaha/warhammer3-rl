"""Recover coarse expert commands from observed state changes plus command events.

Events expose the target, not the issuing unit. Labels are therefore inferred,
never represented as an exact replay-command decode. No future state is input.
"""
import argparse
from bisect import bisect_right
from collections import Counter
import gzip
import json
import math
from pathlib import Path

import numpy as np

from bridge import ROOT
from capture_catalog import entries
from unit_policy import ATTACK_START, MOVE_START, POINT_ACTION, candidates, controllable, distance


def infer_label(before,after,u,v,events):
    if not controllable(u) or not controllable(v):
        return None
    target=v.get('target')
    if target and target!=u.get('target') and any(e['name']=='Attack Unit' and e.get('target')==target for e in events):
        _,choices,mask,orders,enemies=candidates(before,u)
        match=next((i for i,e in enumerate(enemies) if e['id']==target),None)
        return (ATTACK_START+match,'attack_event',0.) if match is not None else None
    # An attack order's ordered_position follows the unit: never label that as a move.
    if target or not any(e['name'].startswith('Move') for e in events):
        return None
    x,z=v.get('ordered_x',v['x']),v.get('ordered_z',v['z'])
    delta=math.hypot(x-u.get('ordered_x',u['x']),z-u.get('ordered_z',u['z']))
    travel=math.hypot(x-u['x'],z-u['z'])
    if delta<4 or travel<12 or not v.get('moving'):
        return None
    _,choices,mask,orders,enemies=candidates(before,u)
    goal=np.array([(x-u['x'])/500,(z-u['z'])/500])
    possible=[i for i in range(MOVE_START,POINT_ACTION+1) if mask[i]]
    label=min(possible,key=lambda i:float(np.linalg.norm(choices[i,5:7]-goal)))
    error=float(np.linalg.norm(choices[label,5:7]-goal)*500)
    # Long, unrepresentable moves are omitted instead of pretending they were exact.
    if error>max(18.,travel*.45):
        return None
    return label,'move_event',error


def build(output,allow_partial=False):
    catalog=[e for e in entries() if e['status']=='complete']
    if len(catalog)!=9 and not allow_partial:
        raise ValueError(f'Need all nine complete replay captures, found {len(catalog)}')
    rng=np.random.default_rng(117)
    own_rows=[]; choice_rows=[]; masks=[]; labels=[]; groups=[]; provenance=[]
    summaries=[]
    for group,item in enumerate(sorted(catalog,key=lambda e:e['source_name'])):
        archive=ROOT/item['archive']
        states=[json.loads(x) for x in gzip.open(archive,'rt',encoding='utf-8')]
        events=[json.loads(x) for x in (archive.parent/'events.jsonl').read_text(encoding='utf-8').splitlines()]
        times=[e['time_ms'] for e in events]
        explicit=[]; holds=[]; counts=Counter()
        for frame,(before,after) in enumerate(zip(states,states[1:])):
            if before['phase']!='Deployed' or after['terminal'] or after['time_ms']-before['time_ms']>1000:
                continue
            # Include an event exactly on the before-frame boundary; changed-order
            # checks still prevent duplicated labels in the following interval.
            lo=bisect_right(times,before['time_ms']-1)
            hi=bisect_right(times,after['time_ms'])
            nearby=events[lo:hi]
            nxt={u['id']:u for u in after['units']}
            for u in before['units']:
                v=nxt.get(u['id'])
                if not v or not controllable(u) or not controllable(v):
                    continue
                label=infer_label(before,after,u,v,nearby) if nearby else None
                if label:
                    explicit.append((before,u,label,frame))
                    counts[label[1]]+=1
                elif frame%10==0 and not nearby and (u.get('target') or u.get('moving')):
                    # Conservative continuation examples at a lower rate.
                    if u.get('target')==v.get('target') and math.hypot(u.get('ordered_x',u['x'])-v.get('ordered_x',v['x']),u.get('ordered_z',u['z'])-v.get('ordered_z',v['z']))<2:
                        holds.append((before,u,(0,'continuation',0.),frame))
        keep=min(len(holds),len(explicit)//4)
        selected=explicit+[holds[i] for i in rng.choice(len(holds),keep,replace=False)] if holds else explicit
        counts['continuation']=keep
        errors=[]
        for state,u,(label,kind,error),frame in selected:
            own,choices,mask,_,_=candidates(state,u)
            if not mask[label]:
                raise ValueError('Expert label violates action mask')
            own_rows.append(own); choice_rows.append(choices); masks.append(mask); labels.append(label); groups.append(group)
            provenance.append({'replay_sha256':item['source_sha256'],'frame':frame,'time_ms':state['time_ms'],
                               'unit_id':u['id'],'alliance':u['alliance'],'label':int(label),'evidence':kind,'move_error_m':error})
            if kind=='move_event': errors.append(error)
        summaries.append({'group':group,'source':item['source_name'],'sha256':item['source_sha256'],
                          'frames':len(states),'events':len(events),'samples':len(selected),'labels':dict(counts),
                          'mean_move_quantization_error_m':float(np.mean(errors)) if errors else None})
        print(json.dumps(summaries[-1],ensure_ascii=False),flush=True)
    output.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(output/'dataset.npz',own=np.asarray(own_rows),choices=np.asarray(choice_rows),
                        masks=np.asarray(masks),labels=np.asarray(labels,dtype=np.int64),groups=np.asarray(groups,dtype=np.int64))
    (output/'provenance.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in provenance),encoding='utf-8')
    (output/'summary.json').write_text(json.dumps({'replays':summaries,'samples':len(labels),
        'label_method':'state-change plus command-event corroboration; coarse inferred labels',
        'limitations':['issuing unit inferred','movement quantized','abilities/formations not modeled','replay version compatibility not guaranteed']},ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--output',type=Path,default=ROOT/'demonstrations/processed-v1'); p.add_argument('--allow-partial',action='store_true')
    a=p.parse_args(); build(a.output,a.allow_partial)
