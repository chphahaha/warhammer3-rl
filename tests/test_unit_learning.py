"""Learning contracts using synthetic/recorded fixtures, not training experience."""
import copy
import json
from pathlib import Path
import sys

import numpy as np
import pytest
import torch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from bridge import ROOT
from prepare_experts import infer_label
from unit_policy import UnitPolicy,candidates,encode_army,controllable,MOVE_START,N_ACTIONS
from unit_ppo import advantages,update


@pytest.fixture
def state():
    return json.loads((ROOT/'tests/fixtures/smoke_move.json').read_text())['after_move']


def test_candidates_only_issue_valid_local_orders(state):
    state['units'][0]['routing']=True
    own,choices,mask,orders,ids=encode_army(state)
    assert len(ids)==sum(u['own'] and controllable(u) for u in state['units'])
    enemies={u['id'] for u in state['units'] if not u['own']}
    for uid,options in zip(ids,orders):
        for order in options:
            if order:
                parts=order.split(); assert parts[1]==uid
                if parts[0]=='ATTACK': assert parts[2] in enemies
    model=UnitPolicy()
    logits=model.logits(torch.from_numpy(own),torch.from_numpy(choices),torch.from_numpy(mask))
    assert torch.isfinite(logits).all()
    assert np.all(mask[np.arange(len(mask)),logits.argmax(-1).numpy()])


def test_features_do_not_leak_world_origin(state):
    u=next(u for u in state['units'] if u['own'])
    a=candidates(state,u)
    moved=copy.deepcopy(state)
    for v in moved['units']+moved['points']:
        for key,shift in [('x',123),('z',-87),('ordered_x',123),('ordered_z',-87)]:
            if key in v: v[key]+=shift
    b=candidates(moved,next(v for v in moved['units'] if v['id']==u['id']))
    np.testing.assert_allclose(a[0],b[0],atol=1e-6)
    np.testing.assert_allclose(a[1],b[1],atol=1e-6)


def test_auto_acquired_target_is_not_an_expert_attack(state):
    u=next(u for u in state['units'] if u['own']); v=copy.deepcopy(u)
    target=next(e for e in state['units'] if not e['own'])['id']; v['target']=target; u.pop('target',None)
    assert infer_label(state,state,u,v,[]) is None
    label=infer_label(state,state,u,v,[{'name':'Attack Unit','target':target}])
    assert label is not None and 2<=label[0]<MOVE_START
    assert infer_label(state,state,u,v,[{'name':'Attack Unit','target':'unrelated'}]) is None


def test_attack_position_changes_are_not_move_labels(state):
    u=next(u for u in state['units'] if u['own']); v=copy.deepcopy(u)
    v.update(target='enemy',ordered_x=u['x']+80,ordered_z=u['z'],moving=True)
    assert infer_label(state,state,u,v,[{'name':'Move'}]) is None


def test_gae_cuts_episode_boundaries_and_bootstraps_truncation():
    rows=[dict(reward=1.,value=.2,next_value=999.,terminal=True,done=True),
          dict(reward=2.,value=.3,next_value=.5,terminal=False,done=True)]
    _,returns=advantages(rows,gamma=.9,lam=1.)
    np.testing.assert_allclose(returns,[1.,2.45],atol=1e-6)


def test_ppo_update_is_finite_with_variable_army_sizes(state):
    torch.set_num_threads(2); torch.manual_seed(3)
    model=UnitPolicy(); own,choices,mask,_,_=encode_army(state)
    own,choices,mask=map(torch.from_numpy,(own,choices,mask))
    rows=[]
    for n in (2,1):
        x,c,m=own[:n],choices[:n],mask[:n]
        with torch.no_grad():
            dist=torch.distributions.Categorical(logits=model.logits(x,c,m)); action=dist.sample()
            logp=dist.log_prob(action); value=float(model.value(x))
        rows.append(dict(own=x,choices=c,mask=m,action=action,log_prob=logp,value=value,next_value=0.,reward=.2*n,terminal=True,done=True))
    expert=dict(own=own,choices=choices,masks=mask,labels=torch.zeros(len(own),dtype=torch.long))
    initial=next(model.actor.parameters()).detach().clone()
    report=update(model,torch.optim.Adam(model.parameters(),lr=1e-3),rows,expert,epochs=1)
    assert all(np.isfinite(v) for v in report.values())
    assert not torch.equal(initial,next(model.actor.parameters()))
    assert report['unit_decisions']==3


def test_checkpoint_round_trip(tmp_path):
    model=UnitPolicy(); path=tmp_path/'policy.pt'; model.save(path,{'stage':'test'})
    loaded,meta=UnitPolicy.load(path)
    assert meta=={'stage':'test'}
    for x,y in zip(model.parameters(),loaded.parameters()): torch.testing.assert_close(x,y)
