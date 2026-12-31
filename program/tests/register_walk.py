"""Send random booking, invitation, reply and loss actions to the register and compare each step with the rules.
Run from the archive folder: python -B tests/register_walk.py"""
import random,sys,tempfile
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from judgment_guard.refusal import Refusal
rng=random.Random(20261230);seen=Counter();N=1000
with tempfile.TemporaryDirectory() as t:
    now=[1000];g=Refusal(Path(t)/'w.sqlite',clock=lambda:now[0])
    for n in range(N):
        now[0]=1000+n*1000;c=f'c{n}';due=now[0]+rng.randint(60,400);s=g.register(c,'lee','mira','proof',due)
        version=0;live=None;closed=False;screens=[s['epoch']];slot=0
        for _ in range(rng.randint(6,16)):
            now[0]+=rng.choice((0,1,5,20));before=g.view(c);screens.append(before['epoch']);op=rng.choice(dict(gap='reserve reserve reserve invite reply',covered='invite invite invite reply revoke reserve',invited='reply reply reply revoke invite',accepted='reply revoke reserve invite').get(before['state'],'reserve reply revoke invite').split());seen['actions']+=1
            if before['state']=='closed':live=None
            if op=='reserve':
                version+=1;slot+=1;bad=rng.random()<.45;x=dict(slot=f'{c}-{slot}',provider=f'press-{n}-{slot}',work='proof',ready=due-1,through=due,authorized=True,agreed=True,accepted=True,unencumbered=True)
                if bad:
                    k,v=rng.choice((('ready',due+1),('through',due-1),('authorized',False),('agreed',False),('accepted',False),('unencumbered',None),('provider','lee'),('provider','mira'),('work','poster')));x[k]=v
                a=g.reserve(c,version=version,**x);took='rejected' not in a and a['protected']
                assert not(bad and took);assert not(live and took)
                if took:live=a['receipt'];seen['places booked']+=1
                elif bad and not live and a['state']!='closed':seen['defective offers refused']+=1
            elif op=='invite':
                a=g.invite(c);opened='rejected' not in a
                if opened:assert live and a['receipt']==live and not closed and before['answer']=='none';seen['invitations']+=1
            elif op=='revoke':
                a=g.revoke(c)
                if 'rejected' not in a:assert live and not a['protected'] and a['answer']!='yes';live=None;seen['places lost']+=1
            else:
                r=rng.choice(('yes',)*7+('defer','no','withdraw','withdraw')) if before['answer']!='yes' else rng.choice(('withdraw','withdraw','no','yes'));e=rng.choice(screens) if rng.random()<.5 else before['epoch'];a=g.reply(c,'lee',dict(op=r,epoch=e));took='rejected' not in a
                if r in('no','withdraw') and before['state']!='closed' and not closed:
                    assert took and a['state'] in('declined','withdrawn');closed=True;seen['requests to decline or withdraw']+=1;seen['of those, from an older screen']+=e!=before['epoch'];seen['of those, after a yes']+=before['answer']=='yes'
                elif took:
                    assert live and e==before['epoch'] and before['state'] in('invited','deferred') and not closed;seen['yes']+=r=='yes'
            a=g.view(c)
            if a['state']!='closed':
                assert a['protected']==bool(live) and (a['receipt']==live if live else a['receipt'] is None)
                assert not closed or a['answer'] in('no','withdraw')
                if live:z=g.assignment(c);assert z['revoked'] is None and z['receipt']==live
print(dict(seen))
print(f'Every step met the rules in {N} random cases')
