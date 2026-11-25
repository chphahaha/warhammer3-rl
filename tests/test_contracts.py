"""Contract tests; fixtures are never used as RL training data."""
import copy
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pytest
from lupa.lua51 import LuaRuntime

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from bridge import Bridge, ROOT
from environment import encode, potential, transition_reward, OBS_SIZE, GAMMA
from tactics import TACTICS, command_orders


@pytest.fixture
def state():
    return json.loads((ROOT/'tests/fixtures/smoke_move.json').read_text())['after_move']


def test_encoding_is_finite_and_order_invariant(state):
    first=encode(state)
    state['units'].reverse()
    assert first.shape==(OBS_SIZE,)
    assert np.isfinite(first).all()
    np.testing.assert_array_equal(first,encode(state))


def test_oversized_army_is_rejected(state):
    state['units']=state['units']*4
    with pytest.raises(ValueError,match='army size'):
        encode(state)


@pytest.mark.parametrize('action',range(len(TACTICS)))
def test_orders_only_control_active_local_units(state,action):
    state['units'][0]['routing']=True
    own={u['id'] for u in state['units'] if u['own'] and not u['routing'] and not u['shattered']}
    enemy={u['id'] for u in state['units'] if not u['own']}
    for line in command_orders(state,action):
        parts=line.split()
        assert parts[1] in own
        if parts[0]=='ATTACK':
            assert parts[2] in enemy
        else:
            assert parts[0]=='MOVE'
            assert np.isfinite([float(parts[2]),float(parts[3])]).all()


@pytest.mark.parametrize('winner,result',[(1,1.),(2,-1.),(-1,0.)])
def test_terminal_reward_uses_engine_result(state,winner,result):
    end=copy.deepcopy(state)
    end.update(terminal=True,winner=winner)
    assert transition_reward(state,end)==pytest.approx(result-potential(state))


def test_uncertain_terminal_result_is_not_labeled(state):
    end=copy.deepcopy(state)
    end.update(terminal=True,winner=0)
    with pytest.raises(ValueError,match='without decided result'):
        transition_reward(state,end)


def test_shaping_telescopes_to_terminal_reward(state):
    middle=copy.deepcopy(state)
    middle['units'][0]['hp']=.2
    end=copy.deepcopy(middle)
    end.update(terminal=True,winner=state['player_alliance'])
    discounted=transition_reward(state,middle)+GAMMA*transition_reward(middle,end)
    assert discounted==pytest.approx(GAMMA-potential(state))


def test_transport_uses_file_freshness_and_blocks_pending(tmp_path,state):
    path=tmp_path/'state.json'
    state['unix_time']=1  # The game may freeze its Lua clock.
    path.write_text(json.dumps(state))
    bridge=Bridge(tmp_path)
    assert bridge.read()['session']==state['session']
    os.utime(path,(time.time()-60,time.time()-60))
    with pytest.raises(ValueError,match='Stale'):
        bridge.read()
    state['pending']=999
    with pytest.raises(RuntimeError,match='already pending'):
        bridge.send(state,'step')


def test_json_runs_with_games_restricted_math_library():
    source=(ROOT/'mod/codex_private_rl_bridge.lua').read_text()
    serializer=source[source.index('local function quote'):source.index('local session')]
    lua=LuaRuntime()
    lua.execute('math.huge=nil')
    encode_lua=lua.execute(serializer+'\nreturn json')
    value=lua.table_from({'name':'a\\b\n"c','value':1.25,'items':lua.table_from({'__array':True,1:False,2:7})})
    assert json.loads(encode_lua(value))=={'name':'a\\b\n"c','value':1.25,'items':[False,7]}
