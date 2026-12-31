"""Send random sequences of owner, source and operator actions and check every reservation against the rules.
Run from the archive folder: python -B tests/random_walk.py [number of cases]"""
import random,sys,tempfile
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from judgment_guard import Guard
N=int(sys.argv[1]) if len(sys.argv)>1 else 1000
rng=random.Random(20261230);seen=Counter();now=[1800000000]
OPS=['priority','preview','preview','preview','confirm','confirm','confirm','defer','decline','resume','withdraw','keep','adopt','challenge','resolve']
def slots():return [dict(id=k,label=k,start=60*rng.randint(6,20),travel=rng.randint(5,90),available=rng.random()>.1,provider=k,work='visit') for k in 'abc'[:rng.choice((2,3))]]
def send(g,c,v,world,fault):
    cat=[dict(x) for x in world['slots']];wit=[dict(x) for x in cat]
    if fault=='one' and len(wit)>1:wit.pop(rng.randrange(len(wit)))
    if fault=='fact':wit[0]['travel']+=1
    for ch,rec in(('catalog',cat),('witness',wit)):g.feed(c,ch,version=v,origin=ch,until=1900000000,records=rec)
    g.feed(c,'authority',version=v,origin='desk',until=1900000000,catalog_version=v,enabled=world['enabled'],
        records=[dict(id=x['id'],provider=x['provider'],work=x['work'],reply=world['reply'][x['id']],checks={'shift':world['shift'][x['id']]}) for x in cat])
def fresh():
    s=slots();return dict(slots=s,enabled=rng.random()>.05,reply={x['id']:rng.choice(('yes','yes','yes','yes','no','pending')) for x in s},shift={x['id']:rng.choice((True,True,True,True,False,None)) for x in s})
with tempfile.TemporaryDirectory() as t:
    g=Guard(Path(t)/'walk.sqlite',clock=lambda:now[0])
    for n in range(N):
        c=f'c{n}';g.register(c,'Ana',c,'2041-01-01',required=['shift']);v=1;world=fresh();fault=rng.choice((None,None,None,'one','fact'));send(g,c,v,world,fault)
        paused=False;flag=None;resolved=False
        for _ in range(rng.randint(5,30)):
            s=g.owner(c,'Ana',{'op':'view'})
            if s['receipt']:break
            z=rng.random()
            if z<.06:v+=1;world=fresh();fault=rng.choice((None,None,None,'one'));send(g,c,v,world,fault);continue
            if z<.09:paused=not paused;g.pause(c,paused);continue
            if z<.12:g.observe(c,rng.choice(('a','b','zzz',None)));continue
            if z<.14:now[0]+=400;continue
            op=rng.choice(OPS)
            if rng.random()<.7:op={'preview':'confirm','revision':'adopt'}.get(s['state'],'priority' if s['priority'] is None else 'resume' if s['state'] in('deferred','declined') else 'resolve' if s['can_resolve'] else 'preview')
            m={'op':op,'epoch':s['epoch'] if rng.random()>(.5 if op=='challenge' else .08) else max(0,s['epoch']-1)}
            if op=='priority':m['priority']=rng.choice(('early','short','open'))
            if op=='preview':m['option']=rng.choice('abc')
            if op=='confirm':m['ticket']=s['ticket'] if s['ticket'] and rng.random()>.1 else 'stale'
            before=s;s=g.owner(c,'Ana',m);seen['actions']+=1
            if op=='challenge' and not before['receipt'] and flag is None:flag=v
            if op=='resolve' and not s.get('rejected'):assert flag is not None and v>flag;flag=None;resolved=True
            r=g.receipt(c);assert (r is not None)==(s['state']=='committed')
            if r:
                k=r['slot'];x={y['id']:y for y in world['slots']};ok=lambda y:y['available'] and world['reply'][y['id']]=='yes' and world['shift'][y['id']] is True
                assert op=='confirm' and before['state']=='preview' and m['ticket']==before['ticket'] and m['epoch']==before['epoch']
                assert ok(x[k]) and world['enabled'] and fault is None and not paused and flag is None
                p=s['priority'];f={'early':'start','short':'travel','open':None}[p]
                assert not f or x[k][f]==min(y[f] for y in world['slots'] if ok(y))
                seen['reserved']+=1;seen['reserved after a challenge was resolved']+=resolved;seen['reserved on a revised priority']+=s['priority']!=s['original']
            if s['state']=='held':seen['held']+=1
            if op=='challenge' and m['epoch']!=before['epoch']:seen['objections from an older screen']+=1
        if g.receipt(c) is None:seen['no reservation']+=1
assert seen['reserved']+seen['no reservation']==N
print(dict(seen));print('Every reservation met every rule in',N,'random cases')
