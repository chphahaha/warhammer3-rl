"""Seven explicit tactical macros selected by the learned policy.

This first research agent learns macro selection, not individual mouse actions.
Only ordinary movement/attack orders are emitted. No health or resource changes.
"""
import math

TACTICS = ['continue_orders', 'attack_nearest', 'focus_ranged', 'cavalry_flank',
           'focus_weak', 'ranged_spacing', 'protect_wounded']


def active(unit):
    return unit['men'] > 0 and not unit['shattered'] and not unit['routing'] and unit.get('deployed') is not False


def distance(a,b):
    return math.hypot(a['x']-b['x'],a['z']-b['z'])


def command_orders(state, action):
    if not 0 <= action < len(TACTICS):
        raise ValueError('Invalid tactical action')
    own=[u for u in state['units'] if u['own'] and active(u)]
    enemy=[u for u in state['units'] if u['alliance']!=state['player_alliance'] and active(u)]
    if action==0 or not own:
        return []
    orders=[]
    for i,u in enumerate(own):
        target=min(enemy,key=lambda e:distance(u,e)) if enemy else None
        goal=None
        if action==2 and enemy:
            ranged=[e for e in enemy if e.get('range',0)>50 and e.get('ammo',0)>0]
            if ranged:
                target=min(ranged,key=lambda e:distance(u,e))
        if action==3 and target and u['cavalry'] and not u['melee'] and distance(u,target)>60:
            # Move around the enemy line rather than charge through its front.
            cx=sum(e['x'] for e in enemy)/len(enemy)
            cz=sum(e['z'] for e in enemy)/len(enemy)
            dx,dz=cx-u['x'],cz-u['z']
            length=max(1,math.hypot(dx,dz))
            sign=1 if i%2==0 else -1
            goal={'x':cx+sign*dz/length*75,'z':cz-sign*dx/length*75}
        if action==4 and enemy:
            target=min(enemy,key=lambda e:distance(u,e)+180*e['hp'])
        if target and ((action==5 and u.get('range',0)>50 and u.get('ammo',0)>0 and distance(u,target)<u['range']*.65)
                       or (action==6 and u['hp']<.35)):
            dx,dz=u['x']-target['x'],u['z']-target['z']
            length=max(1,math.hypot(dx,dz))
            goal={'x':u['x']+dx/length*45,'z':u['z']+dz/length*45}
        if goal:
            orders.append(f"MOVE {u['id']} {goal['x']:.3f} {goal['z']:.3f}")
        elif target:
            orders.append(f"ATTACK {u['id']} {target['id']}")
    return orders
