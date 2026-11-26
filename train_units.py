"""Run BC-initialized policies in the actual single-player conquest game."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import time

import numpy as np
import torch
from torch.distributions import Categorical

from behavior_clone import tensors
from bridge import Bridge,ROOT
from environment import transition_reward
from lease import RuntimeLease
from unit_policy import UnitPolicy,encode_army,MOVE_START,POINT_ACTION
from unit_ppo import update


def roster(state):
    return sorted((u['alliance'],u['army'],u['key']) for u in state['units'])


def append(path,row):
    with path.open('a',encoding='utf-8') as f: f.write(json.dumps(row,ensure_ascii=False)+'\n')


def battle_metrics(state):
    result={}
    for side in ('own','enemy'):
        units=[u for u in state['units'] if (u['alliance']==state['player_alliance'])==(side=='own')]
        result[side+'_mean_hp']=sum(u['hp'] for u in units)/max(1,len(units))
        result[side+'_remaining_men']=sum(u['men'] for u in units)
        result[side+'_unbroken_units']=sum(u['men']>0 and not u['routing'] and not u['shattered'] for u in units)
    result['point_owners']=[{'id':p['id'],'owner':p['owner']} for p in state['points'] if p['victory']]
    return result


def encode_torch(state):
    own,choices,mask,orders,ids=encode_army(state)
    return torch.from_numpy(own),torch.from_numpy(choices),torch.from_numpy(mask),orders,ids


def main(args):
    torch.set_num_threads(4); torch.manual_seed(args.seed); np.random.seed(args.seed)
    model,origin=UnitPolicy.load(args.model)
    if origin.get('stage') not in ('behavior_cloning_all_nine','ppo_after_nine_replays'):
        raise ValueError('Train/evaluation requires a model learned from all nine expert replays')
    scenario=json.loads(args.scenario.read_text(encoding='utf-8'))
    if scenario.get('mode')!='conquest' or scenario.get('map')!='Glacial Lake' or not scenario.get('verified_in_game_ui'):
        raise ValueError('The required scenario is conquest on Glacial Lake, verified in game')
    optimizer=torch.optim.Adam(model.parameters(),lr=1e-4)
    expert=tensors(args.dataset) if args.train else None
    if args.output.exists() and any(args.output.iterdir()):
        raise ValueError('Use a new empty output directory for each experiment')
    args.output.mkdir(parents=True,exist_ok=True)
    config={**vars(args),'model_sha256':hashlib.sha256(args.model.read_bytes()).hexdigest(),'scenario':scenario,
            'start_utc':datetime.now(timezone.utc).isoformat(),'algorithm':'shared-unit PPO with pooled critic and BC auxiliary loss',
            'dataset_sha256':hashlib.sha256(args.dataset.read_bytes()).hexdigest() if args.train else None,
            'source_sha256':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in
                ('bridge.py','train_units.py','unit_policy.py','unit_ppo.py','mod/codex_private_rl_bridge.lua')}}
    (args.output/'config.json').write_text(json.dumps(config,default=str,ensure_ascii=False,indent=2),encoding='utf-8')
    bridge=Bridge(); rows=[]; total_steps=0; updates=0; episodes=0; decisions=0; completed=[]
    optimized_steps=0; optimized_decisions=0
    start=time.monotonic(); cutoff=start+args.seconds; first=True; base_roster=None; state=None
    current_return=0.; episode_steps=0; episode_finished=False; completed_normally=False
    def save(tag):
        if args.train:
            meta={'stage':'ppo_after_nine_replays','parent_model_sha256':config['model_sha256'],'origin':origin,
                  'game_steps':total_steps,'updates':updates,'unit_decisions':decisions,'episodes':episodes,
                  'optimized_game_steps':optimized_steps,'optimized_unit_decisions':optimized_decisions,
                  'scenario':scenario,'seed':args.seed,'saved_utc':datetime.now(timezone.utc).isoformat()}
            model.save(args.output/(tag+'.pt'),meta)
    try:
        with RuntimeLease():
            while time.monotonic()<cutoff and episodes<args.episodes:
                if (ROOT/'runtime/stop.txt').exists(): break
                state=bridge.reset(restart=not first or args.restart_first); first=False
                if state['battle_type']!='conquest' or state['replay'] or state['multiplayer']:
                    raise ValueError('Requires a single-player conquest training battle')
                if base_roster is None: base_roster=roster(state)
                elif roster(state)!=base_roster: raise ValueError('Restart changed the training roster')
                if scenario.get('roster') and roster(state)!=[tuple(u) for u in scenario['roster']]:
                    raise ValueError('Observed roster differs from the verified scenario')
                initial_ms=state['time_ms']; current_return=0.; episode_steps=0; action_counts=Counter(); episode_finished=False
                (args.output/f"initial_{state['session']}.json").write_text(json.dumps(state),encoding='utf-8')
                while time.monotonic()<cutoff:
                    if (ROOT/'runtime/stop.txt').exists(): break
                    own,choices,mask,possible,ids=encode_torch(state)
                    with torch.no_grad():
                        dist=Categorical(logits=model.logits(own,choices,mask))
                        action=dist.sample() if args.train or args.stochastic_eval else dist.logits.argmax(-1)
                        log_prob=dist.log_prob(action); value=float(model.value(own))
                    orders=[possible[i][int(a)] for i,a in enumerate(action) if possible[i][int(a)] is not None]
                    previous=state; state=bridge.command('step',orders,dt_ms=args.dt_ms,speed=args.speed)
                    if state['session']!=previous['session'] or (state['time_ms']<=previous['time_ms'] and not state['terminal']):
                        raise RuntimeError('Invalid acknowledged transition')
                    reward=transition_reward(previous,state)
                    elapsed=(state['time_ms']-initial_ms)/1000
                    truncated=elapsed>=args.max_game_seconds and not state['terminal']
                    with torch.no_grad(): next_value=0. if state['terminal'] else float(model.value(encode_torch(state)[0]))
                    if args.train:
                        rows.append({'own':own,'choices':choices,'mask':mask,'action':action,'log_prob':log_prob,
                                     'value':value,'next_value':next_value,'reward':reward,'terminal':state['terminal'],
                                     'done':state['terminal'] or truncated,'active_units':len(ids)})
                    total_steps+=1; episode_steps+=1; decisions+=len(ids); current_return+=reward
                    action_counts.update('continue' if a==0 else 'halt' if a==1 else 'attack' if a<MOVE_START else 'capture' if a==POINT_ACTION else 'move' for a in action.tolist())
                    append(args.output/'transitions.jsonl',{'session':state['session'],'step':total_steps,'ack':state['ack'],
                        'time_ms':state['time_ms'],'reward':reward,'terminal':state['terminal'],'truncated':truncated,
                        'unit_ids':ids,'actions':action.tolist(),'orders':orders})
                    if total_steps%16==0 or state['terminal'] or truncated:
                        (args.output/'latest_state.json').write_text(json.dumps(state),encoding='utf-8')
                        print('PROGRESS '+json.dumps({'steps':total_steps,'episodes':episodes,'updates':updates,'game_seconds':elapsed}),flush=True)
                    if args.train and len(rows)>=args.rollout:
                        report=update(model,optimizer,rows,expert); updates+=1
                        optimized_steps+=len(rows); optimized_decisions+=sum(r['active_units'] for r in rows)
                        append(args.output/'updates.jsonl',{'update':updates,'total_steps':total_steps,**report})
                        print('UPDATE '+json.dumps(report),flush=True); rows=[]; save('latest')
                    if state['terminal'] or truncated:
                        episodes+=1
                        result={'episode':episodes,'session':state['session'],'steps':episode_steps,'game_seconds':elapsed,
                                'winner':state['winner'] if state['terminal'] else None,'player_alliance':state['player_alliance'],
                                'win':bool(state['terminal'] and state['winner']==state['player_alliance']),
                                'terminal':state['terminal'],'truncated':truncated,'return':current_return,'actions':dict(action_counts),
                                **battle_metrics(state)}
                        episode_finished=True
                        completed.append(result); append(args.output/'episodes.jsonl',result)
                        (args.output/f"final_{state['session']}.json").write_text(json.dumps(state),encoding='utf-8')
                        print('EPISODE '+json.dumps(result),flush=True); break
                if (ROOT/'runtime/stop.txt').exists(): break
            if args.train and rows:
                report=update(model,optimizer,rows,expert); updates+=1
                optimized_steps+=len(rows); optimized_decisions+=sum(r['active_units'] for r in rows)
                append(args.output/'updates.jsonl',{'update':updates,'total_steps':total_steps,'partial_rollout':True,**report})
                rows=[]
            save('final')
            completed_normally=True
    finally:
        save('interrupted' if rows else 'checkpoint')
        summary={'train':args.train,'game_steps':total_steps,'unit_decisions':decisions,'updates':updates,
                 'completed_normally':completed_normally,'finished_utc':datetime.now(timezone.utc).isoformat(),
                 'optimized_game_steps':optimized_steps,'optimized_unit_decisions':optimized_decisions,
                 'completed_episodes':episodes,'wins':sum(r['win'] for r in completed),'wall_seconds':time.monotonic()-start,
                 'unfinished_episode_steps':0 if episode_finished else episode_steps,
                 'game_mode':'conquest','map':'Glacial Lake','origin':origin}
        (args.output/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
        print('RUN_SUMMARY '+json.dumps(summary,ensure_ascii=False),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--train',action='store_true'); p.add_argument('--model',type=Path,required=True)
    p.add_argument('--scenario',type=Path,default=ROOT/'runtime/scenario-glacial-lake.json')
    p.add_argument('--dataset',type=Path,default=ROOT/'demonstrations/processed-v1/dataset.npz'); p.add_argument('--output',type=Path,required=True)
    p.add_argument('--seconds',type=float,default=3600); p.add_argument('--episodes',type=int,default=10000)
    p.add_argument('--dt-ms',type=int,default=6000); p.add_argument('--speed',type=float,default=6.)
    p.add_argument('--max-game-seconds',type=float,default=1200); p.add_argument('--rollout',type=int,default=64)
    p.add_argument('--seed',type=int,default=117); p.add_argument('--restart-first',action='store_true'); p.add_argument('--stochastic-eval',action='store_true')
    main(p.parse_args())
