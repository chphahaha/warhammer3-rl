"""Train PPO against the built-in AI in a running, real custom battle."""
import argparse
import json
import time
from pathlib import Path

import torch
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback
from stable_baselines3.common.monitor import Monitor
from stable_baselines3.common.logger import configure

from bridge import ROOT
from environment import WarhammerEnv, GAMMA
from tactics import TACTICS
from lease import RuntimeLease


class Progress(BaseCallback):
    def __init__(self, folder):
        super().__init__()
        self.folder=folder
        self.last_print=0

    def _on_step(self):
        if self.num_timesteps%64==0:
            self.model.save(self.folder/'checkpoint')
        if time.monotonic()-self.last_print>20:
            self.last_print=time.monotonic()
            info={k:v for k,v in self.locals['infos'][0].items() if k!='terminal_observation'}
            print('PROGRESS '+json.dumps({'steps':self.num_timesteps,'info':info}),flush=True)
        return not (ROOT/'runtime'/'stop.txt').exists()


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--steps',type=int,default=512)
    p.add_argument('--dt-ms',type=int,default=3000)
    p.add_argument('--speed',type=float,default=3)
    p.add_argument('--max-seconds',type=int,default=1200)
    p.add_argument('--seed',type=int,default=42)
    p.add_argument('--resume',type=Path)
    p.add_argument('--run',default=time.strftime('%Y%m%d-%H%M%S'))
    args=p.parse_args()
    if (ROOT/'runtime'/'stop.txt').exists():
        raise SystemExit('runtime/stop.txt exists; remove it before deliberately starting a new run')
    folder=ROOT/'runs'/args.run
    folder.mkdir(parents=True,exist_ok=True)
    torch.set_num_threads(4)
    env=Monitor(WarhammerEnv(dt_ms=args.dt_ms,speed=args.speed,max_seconds=args.max_seconds,log_dir=folder))
    config={**vars(args),'resume':str(args.resume) if args.resume else None,'gamma':GAMMA,
            'tactics':TACTICS,'engine':'real-WH3','opponent':'built-in AI','policy_scope':'tactical-macro-selector',
            'device':'cpu','status':'started'}
    (folder/'config.json').write_text(json.dumps(config,indent=2),encoding='utf-8')
    model=PPO.load(args.resume,env=env,device='cpu') if args.resume else PPO('MlpPolicy',env,
        n_steps=64,batch_size=64,n_epochs=4,gamma=GAMMA,learning_rate=3e-4,ent_coef=.02,
        policy_kwargs={'net_arch':{'pi':[128,128],'vf':[128,128]}},seed=args.seed,device='cpu',verbose=1)
    model.set_logger(configure(str(folder),['stdout','csv']))
    model.save(folder/'initial_policy')
    try:
        model.learn(total_timesteps=args.steps,callback=Progress(folder),reset_num_timesteps=not bool(args.resume))
        model.save(folder/'policy')
        config.update(status='stopped' if (ROOT/'runtime/stop.txt').exists() else 'completed',
                      trained_steps=model.num_timesteps,optimizer_epochs=model._n_updates)
    except BaseException as exc:
        model.save(folder/'interrupted')
        config.update(status='interrupted',trained_steps=model.num_timesteps,error=repr(exc))
        raise
    finally:
        (folder/'config.json').write_text(json.dumps(config,indent=2),encoding='utf-8')
        env.close()


if __name__=='__main__':
    with RuntimeLease():
        main()
