"""Whole-replay validation, then refit the chosen epoch count on all nine games."""
import argparse
import hashlib
import json
from pathlib import Path
import random

import numpy as np
import torch
from torch.nn import functional as F

from bridge import ROOT
from unit_policy import UnitPolicy, MOVE_START, POINT_ACTION, VERSION


def tensors(path):
    data=np.load(path)
    return {k:torch.from_numpy(data[k]) for k in data.files}


def kind(a):
    return torch.where(a<2,a,torch.where(a<MOVE_START,2,torch.where(a<POINT_ACTION,3,4)))


def rotated(own,choices):
    own=own.clone(); choices=choices.clone()
    angle=torch.randint(0,4,(len(own),),device=own.device)*torch.pi/2
    c,s=angle.cos(),angle.sin()
    for i in (14,17,27,30):
        x,z=own[:,i].clone(),own[:,i+1].clone()
        own[:,i],own[:,i+1]=c*x-s*z,s*x+c*z
    x,z=choices[:,:,5].clone(),choices[:,:,6].clone()
    choices[:,:,5]=c[:,None]*x-s[:,None]*z
    choices[:,:,6]=s[:,None]*x+c[:,None]*z
    return own,choices


@torch.no_grad()
def metrics(model,data,indices):
    losses=[]; correct=[]; top5=[]; kinds=[]; attacks=[]
    for ids in indices.split(256):
        logits=model.logits(data['own'][ids],data['choices'][ids],data['masks'][ids])
        y=data['labels'][ids]; pred=logits.argmax(-1)
        losses.extend(F.cross_entropy(logits,y,reduction='none').tolist())
        correct.extend((pred==y).tolist()); top5.extend((logits.topk(5).indices==y[:,None]).any(-1).tolist())
        kinds.extend((kind(pred)==kind(y)).tolist())
        attack=(y>=2)&(y<MOVE_START)
        attacks.extend((pred[attack]==y[attack]).tolist())
    return {'samples':len(indices),'cross_entropy':float(np.mean(losses)),'exact_accuracy':float(np.mean(correct)),
            'top5_accuracy':float(np.mean(top5)),'kind_accuracy':float(np.mean(kinds)),
            'attack_exact_accuracy':float(np.mean(attacks)) if attacks else None}


def epoch(model,optimizer,data,indices,batch_size=128):
    model.train(); order=indices[torch.randperm(len(indices))]; losses=[]
    for ids in order.split(batch_size):
        own,choices=rotated(data['own'][ids],data['choices'][ids])
        logits=model.logits(own,choices,data['masks'][ids])
        loss=F.cross_entropy(logits,data['labels'][ids])
        optimizer.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(model.actor.parameters(),1.)
        optimizer.step(); losses.append(float(loss.detach()))
    return float(np.mean(losses))


def main(args):
    torch.set_num_threads(args.threads); torch.manual_seed(117); np.random.seed(117); random.seed(117)
    data=tensors(args.dataset); groups=sorted(data['groups'].unique().tolist())
    if len(groups)!=9:
        raise ValueError('Production BC requires all nine replay groups')
    # Fixed, declared before tuning: chronological matches 3 and 8 are validation.
    val_groups=[2,7]; train_ids=torch.where(~torch.isin(data['groups'],torch.tensor(val_groups)))[0]
    val_ids=torch.where(torch.isin(data['groups'],torch.tensor(val_groups)))[0]
    args.output.mkdir(parents=True,exist_ok=True)
    model=UnitPolicy(); optimizer=torch.optim.AdamW(model.actor.parameters(),lr=3e-4,weight_decay=1e-4)
    initial=metrics(model,data,val_ids); best=float('inf'); best_epoch=0; history=[]
    for e in range(1,args.epochs+1):
        loss=epoch(model,optimizer,data,train_ids)
        m=metrics(model,data,val_ids); row={'epoch':e,'train_loss':loss,'validation':m}
        history.append(row); print(json.dumps(row),flush=True)
        if m['cross_entropy']<best-1e-4:
            best=m['cross_entropy']; best_epoch=e
            model.save(args.output/'bc-validation.pt',{'stage':'validation','epoch':e,'validation_groups':val_groups})
        if e-best_epoch>=12:
            break
    selected,_=UnitPolicy.load(args.output/'bc-validation.pt')
    validated=metrics(selected,data,val_ids)
    # A separate refit uses every replay; validation numbers above are never
    # attributed to this all-data model or called a PvP win rate.
    torch.manual_seed(117)
    final=UnitPolicy(); optimizer=torch.optim.AdamW(final.actor.parameters(),lr=3e-4,weight_decay=1e-4)
    all_ids=torch.arange(len(data['labels']))
    for e in range(1,best_epoch+1):
        loss=epoch(final,optimizer,data,all_ids)
        if e%5==0 or e==best_epoch: print(json.dumps({'refit_epoch':e,'loss':loss}),flush=True)
    metadata={'stage':'behavior_cloning_all_nine','version':VERSION,'samples':len(all_ids),'replay_groups':groups,
              'selected_epochs':best_epoch,'dataset_sha256':hashlib.sha256(args.dataset.read_bytes()).hexdigest(),
              'validation_before_refit':validated,'seed':117,'source':'inferred real replay commands'}
    final.save(args.output/'expert-bc.pt',metadata)
    report={'metadata':metadata,'validation_group_ids':val_groups,'train_samples':len(train_ids),'validation_samples':len(val_ids),
            'validation_always_continue_accuracy':float((data['labels'][val_ids]==0).float().mean()),
            'initial_untrained_validation':initial,'validation':validated,'all_data_fit':metrics(final,data,all_ids),
            'history':history,'warning':'Action agreement measures inferred-label fit, not PvP skill. Final refit includes validation games.'}
    (args.output/'bc-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print('BC_COMPLETE '+json.dumps(metadata),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--dataset',type=Path,default=ROOT/'demonstrations/processed-v1/dataset.npz')
    p.add_argument('--output',type=Path,default=ROOT/'models/expert-v1'); p.add_argument('--epochs',type=int,default=60); p.add_argument('--threads',type=int,default=4)
    main(p.parse_args())
