"""PPO with a shared unit actor, centralized pooled critic, and BC regularization.

Ratios are clipped per unit (MAPPO-style), not multiplied across a whole army.
Each game step has equal weight regardless of its number of surviving units.
"""
import numpy as np
import torch
from torch.distributions import Categorical
from torch.nn import functional as F


def advantages(rows,gamma=.995,lam=.95):
    result=np.zeros(len(rows),np.float32); carry=0.
    for i in reversed(range(len(rows))):
        row=rows[i]
        delta=row['reward']+gamma*row['next_value']*(not row['terminal'])-row['value']
        carry=delta+gamma*lam*carry*(not row['done'])
        result[i]=carry
    returns=result+np.asarray([r['value'] for r in rows],np.float32)
    normalized=(result-result.mean())/(result.std()+1e-8)
    return normalized,returns


def update(model,optimizer,rows,expert,epochs=4,clip=.1,bc_weight=.05):
    adv,returns=advantages(rows); reports=[]
    for epoch in range(epochs):
        indices=np.random.permutation(len(rows))
        stop=False
        for start in range(0,len(indices),8):
            ids=indices[start:start+8]; actor=[]; values=[]; entropies=[]; kls=[]; clips=[]
            for i in ids:
                r=rows[i]
                dist=Categorical(logits=model.logits(r['own'],r['choices'],r['mask']))
                new=dist.log_prob(r['action']); log_ratio=new-r['log_prob']; ratio=log_ratio.exp()
                advantage=torch.tensor(adv[i])
                actor.append(-torch.minimum(ratio*advantage,ratio.clamp(1-clip,1+clip)*advantage).mean())
                values.append((model.value(r['own'])-returns[i]).square())
                entropies.append(dist.entropy().mean())
                kls.append(((ratio-1)-log_ratio).mean().detach())
                clips.append(((ratio-1).abs()>clip).float().mean().detach())
            p_loss=torch.stack(actor).mean(); v_loss=torch.stack(values).mean(); entropy=torch.stack(entropies).mean()
            sample=torch.randint(len(expert['labels']),(128,))
            bc=F.cross_entropy(model.logits(expert['own'][sample],expert['choices'][sample],expert['masks'][sample]),expert['labels'][sample])
            loss=p_loss+.5*v_loss-.005*entropy+bc_weight*bc
            if not torch.isfinite(loss): raise ValueError('Nonfinite PPO loss')
            optimizer.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(),.5); optimizer.step()
            kl=float(torch.stack(kls).mean())
            reports.append({'policy_loss':float(p_loss.detach()),'value_loss':float(v_loss.detach()),
                            'entropy':float(entropy.detach()),'bc_loss':float(bc.detach()),
                            'approx_kl':kl,'clip_fraction':float(torch.stack(clips).mean())})
            if kl>.03:
                stop=True; break
        if stop: break
    result={k:float(np.mean([r[k] for r in reports])) for k in reports[0]}
    result.update(optimizer_batches=len(reports),epochs_started=epoch+1,game_steps=len(rows),
                  unit_decisions=sum(r.get('active_units',len(r['action'])) for r in rows))
    return result
