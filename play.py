"""Run a frozen tactical policy at normal game speed, with no training resets."""
import argparse
import time
from pathlib import Path

import torch
from stable_baselines3 import PPO

from bridge import Bridge, ROOT
from environment import encode
from tactics import command_orders, TACTICS
from lease import RuntimeLease


def main():
    p=argparse.ArgumentParser()
    p.add_argument('model',type=Path)
    p.add_argument('--interval',type=float,default=3.,help='Minimum seconds of game time between decisions')
    args=p.parse_args()
    torch.set_num_threads(4)
    model=PPO.load(args.model,device='cpu')
    bridge=Bridge()
    state=bridge.wait()
    if state['mode']!='play' or state['battle_type']!='land_normal':
        raise SystemExit('Enable play mode before loading an ordinary land battle')
    session=state['session']
    previous_ms=-100000
    try:
        while not (ROOT/'runtime/stop.txt').exists():
            state=bridge.wait()
            if state['session']!=session or state['terminal'] or state['phase']=='Complete':
                break
            if state['phase']=='Deployed' and state['time_ms']-previous_ms>=args.interval*1000:
                action=int(model.predict(encode(state),deterministic=True)[0])
                bridge.command('act',command_orders(state,action))
                previous_ms=state['time_ms']
                print(f"{previous_ms/1000:.1f}s {TACTICS[action]}",flush=True)
            time.sleep(.05)
    finally:
        try:
            current=bridge.read()
            if current['session']==session:
                bridge.command('release')
        except (OSError,ValueError,TimeoutError,RuntimeError):
            pass


if __name__=='__main__':
    with RuntimeLease():
        main()
