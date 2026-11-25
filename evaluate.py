"""Evaluate a frozen policy or fixed tactical baseline in real land battles."""
import argparse
import json
import time
from pathlib import Path

import torch
from stable_baselines3 import PPO

from bridge import ROOT
from environment import WarhammerEnv
from tactics import TACTICS
from lease import RuntimeLease


def main():
    p=argparse.ArgumentParser()
    choice=p.add_mutually_exclusive_group(required=True)
    choice.add_argument('--model',type=Path)
    choice.add_argument('--baseline',choices=TACTICS)
    p.add_argument('--episodes',type=int,default=3)
    p.add_argument('--dt-ms',type=int,default=3000)
    p.add_argument('--speed',type=float,default=3)
    p.add_argument('--max-seconds',type=int,default=1200)
    p.add_argument('--run',default='eval-'+time.strftime('%Y%m%d-%H%M%S'))
    args=p.parse_args()
    if (ROOT/'runtime/stop.txt').exists():
        raise SystemExit('Stop requested; remove runtime/stop.txt before starting')
    torch.set_num_threads(4)
    model=PPO.load(args.model,device='cpu') if args.model else None
    folder=ROOT/'runs'/args.run
    env=WarhammerEnv(dt_ms=args.dt_ms,speed=args.speed,max_seconds=args.max_seconds,log_dir=folder)
    env.first=False  # Each evaluation starts with a fresh battle.
    results=[]
    try:
        for episode in range(args.episodes):
            obs,info=env.reset()
            while True:
                if (ROOT/'runtime/stop.txt').exists():
                    raise KeyboardInterrupt('Stop requested')
                action=int(model.predict(obs,deterministic=True)[0]) if model else TACTICS.index(args.baseline)
                obs,reward,terminated,truncated,info=env.step(action)
                if terminated or truncated:
                    results.append({'episode':episode+1,**info,'terminal':terminated,'truncated':truncated,
                                    'player_alliance':env.state['player_alliance']})
                    break
    finally:
        folder.mkdir(parents=True,exist_ok=True)
        (folder/'evaluation.json').write_text(json.dumps({'model':str(args.model) if args.model else None,
            'baseline':args.baseline,'requested_episodes':args.episodes,'results':results},indent=2))
        env.close()


if __name__=='__main__':
    with RuntimeLease():
        main()
