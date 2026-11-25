"""Gymnasium adapter for actual WH3 battles; it does not simulate combat."""
import json
import time
from pathlib import Path

import gymnasium as gym
import numpy as np

from bridge import Bridge, ROOT
from tactics import TACTICS, active, command_orders

MAX_UNITS = 40
MAX_POINTS = 8
UNIT_FEATURES = 14
POINT_FEATURES = 7
OBS_SIZE = 2 * MAX_UNITS * UNIT_FEATURES + MAX_POINTS * POINT_FEATURES + 3
GAMMA = .995


def encode(state):
    values=[]
    for own_side in (True,False):
        units=sorted([u for u in state['units'] if (u['alliance']==state['player_alliance'])==own_side],key=lambda u:u['id'])
        if len(units)>MAX_UNITS:
            raise ValueError(f'Unsupported army size: {len(units)} > {MAX_UNITS}')
        for u in units:
            values.extend([1, u['x']/2000, u['z']/2000, u['hp'],u['men']/max(1,u['initial_men']),
                           float(u['routing']),float(u['shattered']),float(u['melee']),float(u['moving']),
                           u.get('ammo',0)/max(1,u.get('starting_ammo',0)),u.get('range',0)/500,
                           u['speed']/30,float(u['cavalry']),float(u['artillery'])])
        values.extend([0.] * ((MAX_UNITS-len(units))*UNIT_FEATURES))
    points=sorted([p for p in state['points'] if p['victory']],key=lambda p:p['id'])
    if len(points)>MAX_POINTS:
        raise ValueError('Unsupported capture-point count')
    for p in points:
        owner=0 if p['owner']==0 else (1 if p['owner']==state['player_alliance'] else -1)
        values.extend([1,p['x']/2000,p['z']/2000,owner,float(p['enabled']),float(p['locked']),float(p['contested'])])
    values.extend([0.] *((MAX_POINTS-len(points))*POINT_FEATURES))
    values.extend([state['time_ms']/1200000,max(-1,state['remaining_time'])/1200,len(points)/MAX_POINTS])
    array=np.asarray(values,dtype=np.float32)
    if array.shape != (OBS_SIZE,) or not np.isfinite(array).all():
        raise ValueError('Invalid observation')
    return np.clip(array,-10,10)


def potential(state):
    """Bounded shaping potential. True game result supplies the terminal reward."""
    own=[u for u in state['units'] if u['alliance']==state['player_alliance']]
    enemies=[u for u in state['units'] if u['alliance']!=state['player_alliance']]
    strength=lambda group:sum(u['hp'] * (0 if u['shattered'] else .5 if u['routing'] else 1) for u in group)/max(1,len(group))
    health=.15*(strength(own)-strength(enemies))
    points=[p for p in state['points'] if p['victory'] and p['enabled'] and not p['locked']]
    control=sum(0 if p['owner']==0 else 1 if p['owner']==state['player_alliance'] else -1 for p in points)/max(1,len(points))
    return health + .35*control


def transition_reward(previous,current,gamma=GAMMA):
    result=0.
    if current['terminal']:
        winner=current['winner']
        if winner in (0,None):
            raise ValueError('Terminal state without decided result')
        result=1. if winner==current['player_alliance'] else 0. if winner==-1 else -1.
    next_potential=0. if current['terminal'] else potential(current)
    return result + gamma*next_potential-potential(previous)


class WarhammerEnv(gym.Env):
    metadata={'render_modes':[]}

    def __init__(self, runtime=None, dt_ms=3000, speed=3., max_seconds=1200, log_dir=None):
        self.bridge=Bridge(runtime)
        self.dt_ms=dt_ms
        self.speed=speed
        self.max_seconds=max_seconds
        self.action_space=gym.spaces.Discrete(len(TACTICS))
        self.observation_space=gym.spaces.Box(-10,10,(OBS_SIZE,),dtype=np.float32)
        self.state=None
        self.first=True
        self.steps=0
        self.total_reward=0.
        self.log_dir=Path(log_dir or ROOT/'runs'/'live')
        self.log_dir.mkdir(parents=True,exist_ok=True)
        self.started=time.monotonic()

    def reset(self,*,seed=None,options=None):
        super().reset(seed=seed)
        self.state=self.bridge.reset(restart=not self.first)
        if self.state['battle_type'] != 'land_normal':
            raise RuntimeError('This policy is configured for ordinary land battles')
        self.first=False
        self.steps=0
        self.total_reward=0.
        self.started=time.monotonic()
        self.start_game_ms=self.state['time_ms']
        (self.log_dir/f"initial_{self.state['session']}.json").write_text(json.dumps(self.state),encoding='utf-8')
        return encode(self.state),{'session':self.state['session']}

    def step(self,action):
        action=int(action)
        if self.state is None or self.state['terminal']:
            raise RuntimeError('reset() is required')
        previous=self.state
        orders=command_orders(previous,action)
        current=self.bridge.command('step',orders,self.dt_ms,self.speed)
        if current['time_ms']<=previous['time_ms'] and not current['terminal']:
            raise RuntimeError('The game acknowledged a step without advancing model time')
        reward=transition_reward(previous,current)
        self.state=current
        self.steps+=1
        self.total_reward+=reward
        elapsed_ms=current['time_ms']-self.start_game_ms
        truncated=elapsed_ms>=self.max_seconds*1000 and not current['terminal']
        info={'session':current['session'],'game_seconds':elapsed_ms/1000,
              'winner':current['winner'],'orders':len(orders),'tactic':TACTICS[action]}
        with (self.log_dir/'transitions.jsonl').open('a',encoding='utf-8') as f:
            f.write(json.dumps({'session':current['session'],'ack':current['ack'],'action':action,
                'reward':reward,'terminal':current['terminal'],'truncated':truncated,'info':info})+'\n')
        if self.steps%16==0 or current['terminal'] or truncated:
            (self.log_dir/'latest_state.json').write_text(json.dumps(current),encoding='utf-8')
        if current['terminal'] or truncated:
            (self.log_dir/f"final_{current['session']}.json").write_text(json.dumps(current),encoding='utf-8')
            result={**info,'steps':self.steps,'reward':self.total_reward,'wall_seconds':time.monotonic()-self.started,
                    'terminal':current['terminal'],'truncated':truncated}
            with (self.log_dir/'episodes.jsonl').open('a',encoding='utf-8') as f:
                f.write(json.dumps(result)+'\n')
            print('EPISODE '+json.dumps(result),flush=True)
        return encode(current),reward,current['terminal'],truncated,info

    def close(self):
        # Leave the single-player training battle paused for inspection.
        pass
