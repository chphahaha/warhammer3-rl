"""Shared per-unit policy. Features are relative; IDs never enter the network."""
import math

import numpy as np
import torch
from torch import nn

VERSION = 'unit-candidates-v1'
MAX_ENEMIES = 40
DIRECTIONS = 16
RADII = (25., 80., 200.)
ATTACK_START = 2
MOVE_START = ATTACK_START + MAX_ENEMIES
POINT_ACTION = MOVE_START + DIRECTIONS * len(RADII)
N_ACTIONS = POINT_ACTION + 1
SELF_DIM = 36
CANDIDATE_DIM = 25


def alive(u):
    return u['men'] > 0 and u['hp'] > 0 and u.get('deployed', True)


def controllable(u):
    return alive(u) and not u['routing'] and not u['shattered'] and u.get('controllable', True)


def distance(a, b):
    return math.hypot(b['x'] - a['x'], b['z'] - a['z'])


def relative(u, x, z):
    # Geometric angle, independent of the engine's bearing convention.
    dx, dz = x-u['x'], z-u['z']
    return dx/500., dz/500., math.hypot(dx,dz)/500.


def properties(u):
    return [u['hp'], u['men']/max(1,u['initial_men']),
            float(u['routing']), float(u['shattered']), float(u['melee']),
            float(u['moving']), u.get('ammo',0)/max(1,u.get('starting_ammo',0)),
            u.get('range',0)/500., u['speed']/30., float(u['cavalry']),
            float(u['artillery']), float(u.get('flying',False)),
            float(u['initial_men']==1), float(u.get('under_fire',False))]


def candidates(state, u):
    enemies=sorted([v for v in state['units'] if v['alliance']!=u['alliance'] and alive(v)],key=lambda v:v['id'])
    if len(enemies)>MAX_ENEMIES:
        raise ValueError('More than 40 living enemies is not supported')
    friends=[v for v in state['units'] if v['alliance']==u['alliance'] and alive(v)]
    point_list=[p for p in state['points'] if p['victory'] and p['enabled']]
    point=min(point_list,key=lambda p:distance(u,p)) if point_list else None
    enemy_center={k:sum(v[k] for v in enemies)/max(1,len(enemies)) for k in ('x','z')}
    friend_center={k:sum(v[k] for v in friends)/max(1,len(friends)) for k in ('x','z')}
    # Orient move candidates toward the current enemy centroid, avoiding map-side bias.
    heading=math.atan2(enemy_center['z']-u['z'],enemy_center['x']-u['x']) if enemies else 0.
    nearest=min(enemies,key=lambda v:distance(u,v)) if enemies else None
    own_strength=sum(v['hp'] for v in friends)/max(1,len(friends))
    foe_strength=sum(v['hp'] for v in enemies)/max(1,len(enemies))
    target=next((v for v in enemies if v['id']==u.get('target')),None)
    goal=relative(u,u.get('ordered_x',u['x']),u.get('ordered_z',u['z']))
    point_feats=relative(u,point['x'],point['z']) if point else (0.,0.,0.)
    owner=0 if not point or point['owner']==0 else 1 if point['owner']==u['alliance'] else -1
    context=properties(u)+list(relative(u,**enemy_center))+list(relative(u,**friend_center))+[
        own_strength,foe_strength,len(friends)/40.,len(enemies)/40.,
        distance(u,nearest)/500. if nearest else 0.,float(target is not None),
        float(u.get('idle',False))]+list(goal)+list(point_feats)+[
        owner,float(point is not None and point['contested']),state['time_ms']/1200000.]
    assert len(context)==SELF_DIM, len(context)
    options=np.zeros((N_ACTIONS,CANDIDATE_DIM),dtype=np.float32)
    mask=np.zeros(N_ACTIONS,dtype=bool)
    orders=[None]*N_ACTIONS
    # Five one-hot kinds: continue, halt, attack, move, capture.
    options[0,0]=1; options[1,1]=1
    mask[:2]=True
    orders[1]=f"HALT {u['id']}"
    for i,v in enumerate(enemies):
        a=ATTACK_START+i
        options[a,2]=1
        options[a,5:8]=relative(u,v['x'],v['z'])
        options[a,8:22]=properties(v)
        options[a,22]=float(v['id']==u.get('target'))
        options[a,23]=float(distance(u,v)<=u.get('range',0))
        mask[a]=True
        orders[a]=f"ATTACK {u['id']} {v['id']}"
    for r,radius in enumerate(RADII):
        for d in range(DIRECTIONS):
            a=MOVE_START+r*DIRECTIONS+d
            angle=heading+2*math.pi*d/DIRECTIONS
            x,z=u['x']+radius*math.cos(angle),u['z']+radius*math.sin(angle)
            options[a,3]=1; options[a,5:8]=relative(u,x,z)
            options[a,22]=math.cos(angle-heading)
            options[a,23]=math.sin(angle-heading)
            mask[a]=True
            orders[a]=f"MOVE {u['id']} {x:.3f} {z:.3f}"
    if point:
        options[POINT_ACTION,4]=1
        options[POINT_ACTION,5:8]=point_feats
        options[POINT_ACTION,22:25]=[owner,float(point['contested']),float(point['locked'])]
        mask[POINT_ACTION]=True
        orders[POINT_ACTION]=f"MOVE {u['id']} {point['x']:.3f} {point['z']:.3f}"
    return np.clip(context,-5,5).astype(np.float32),np.clip(options,-5,5),mask,orders,enemies


def encode_army(state):
    units=sorted([u for u in state['units'] if u['own'] and controllable(u)],key=lambda u:u['id'])
    if not units:
        # One masked dummy keeps critic and rollout shapes well-defined after routing.
        return (np.zeros((1,SELF_DIM),np.float32),np.zeros((1,N_ACTIONS,CANDIDATE_DIM),np.float32),
                np.array([[True]+[False]*(N_ACTIONS-1)]),[[None]*N_ACTIONS],[])
    rows=[candidates(state,u) for u in units]
    return np.stack([r[0] for r in rows]),np.stack([r[1] for r in rows]),np.stack([r[2] for r in rows]),[r[3] for r in rows],[u['id'] for u in units]


class UnitPolicy(nn.Module):
    def __init__(self):
        super().__init__()
        self.actor=nn.Sequential(nn.Linear(SELF_DIM+CANDIDATE_DIM,96),nn.Tanh(),nn.Linear(96,64),nn.Tanh(),nn.Linear(64,1))
        self.critic=nn.Sequential(nn.Linear(SELF_DIM,64),nn.Tanh(),nn.Linear(64,64),nn.Tanh(),nn.Linear(64,1))

    def logits(self, own, choices, mask):
        own=own.unsqueeze(-2).expand(*choices.shape[:-1],SELF_DIM)
        return self.actor(torch.cat([own,choices],dim=-1)).squeeze(-1).masked_fill(~mask,-1e9)

    def value(self, own):
        return self.critic(own.mean(dim=-2)).squeeze(-1)

    def save(self,path,metadata):
        torch.save({'version':VERSION,'state_dict':self.state_dict(),'metadata':metadata},path)

    @classmethod
    def load(cls,path):
        data=torch.load(path,map_location='cpu',weights_only=True)
        if data['version']!=VERSION:
            raise ValueError('Policy feature/action version mismatch')
        model=cls(); model.load_state_dict(data['state_dict'])
        return model,data['metadata']
