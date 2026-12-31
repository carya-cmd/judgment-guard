"""Send random actions to the offers register and compare every step with a separate statement of the rules.
Run from the archive folder: python -B tests/offers_walk.py"""
import random,sqlite3,sys,tempfile
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from judgment_guard.offers import Offers
rng=random.Random(20261230);seen=Counter();N=1000;TTL=60
def rows(path):
    d=sqlite3.connect(path)
    try:return [d.execute(f'SELECT * FROM {t} ORDER BY 1,2').fetchall() for t in('offer_catalog','offer_need','offer_access','offer_release')]
    finally:d.close()
with tempfile.TemporaryDirectory() as t:
    now=[1000];path=Path(t)/'w.sqlite';g=Offers(path,clock=lambda:now[0],ttl=TTL)
    for n in range(N):g.declare(f'c{n}','Print one proof')
    for n in range(N):
        now[0]=1000+n*2000;c=f'c{n}';desk=f'desk{n}';due=now[0]+rng.randint(200,700);need=None;acc={};ended=set();live={};tickets=[]
        def can_see(a):
            return bool(need and now[0]<due and need['active'] is True and need['disclose'] is True and need['safe'] is True and a in acc and acc[a]['authorized'] is True and acc[a]['refused'] is False and acc[a]['audience']=='members' and a not in ended)
        def current(a):
            return a in live and can_see(a) and need['receive'] is True and live[a][1:]==(need['version'],acc[a]['version'])
        for _ in range(rng.randint(10,24)):
            now[0]+=rng.choice((0,1,5,20,45));a=rng.choice(('lee','lee','kim'));op=rng.choice('publish access check check offer offer offer withdraw'.split());seen['actions']+=1
            if need is None and rng.random()<.8:op='publish'
            elif a not in acc and rng.random()<.8:op='access'
            old=rows(path)if op=='check' else None
            if op=='publish':
                v=(need['version'] if need else 0)+rng.choice((1,1,1,0)) or 1;x=dict(active=True,disclose=True,receive=True,safe=True)
                if rng.random()<.4:x[rng.choice(list(x))]=rng.choice((False,None))
                took=g.publish(c,version=v,beneficiary=f'owner{n}',steward=desk,audience='members',deadline=due,**x);assert took==(need is None or v>need['version'])
                if took:need=dict(x,version=v)
            elif op=='access':
                v=(acc[a]['version'] if a in acc else 0)+rng.choice((1,1,1,0)) or 1;x=dict(audience='members',authorized=True,refused=False);r=rng.random()
                if r<.1:x['refused']=True
                elif r<.25:x.update(rng.choice((dict(refused=None),dict(authorized=False),dict(authorized=None),dict(audience='others'))))
                took=g.access(c,a,version=v,**x);assert took==(a not in acc or v>acc[a]['version'])
                if x['refused'] is True:ended.add(a)
                if took:acc[a]=dict(x,version=v)
            elif op=='check':
                r=g.check(c,a);assert r['available']==can_see(a);assert bool(r['ticket'])==(can_see(a) and need['receive'] is True and not current(a))
                seen['private checks']+=1;seen['checks that showed a need']+=r['available']
                if r['ticket']:tickets.append((r['ticket'],a,now[0],need['version'],acc[a]['version']));assert g.destination(c,a,r['ticket'])==desk
                assert rows(path)==old
            elif op=='offer' and tickets:
                k=tickets[-1] if rng.random()<.7 else rng.choice(tickets);a=k[1] if rng.random()<.85 else a
                good=a==k[1] and can_see(a) and need['receive'] is True and now[0]<k[2]+TTL and k[3:]==(need['version'],acc[a]['version']) and not current(a)
                r=g.offer(c,a,k[0]);assert (r['status']=='offered')==good
                if good:live[a]=(r['receipt'],need['version'],acc[a]['version']);seen['offers']+=1
                else:seen['offers refused']+=1
            elif op=='withdraw' and a in live:
                r=g.withdraw(c,a,live[a][0]);assert r['status']=='withdrawn';del live[a];ended.add(a);seen['withdrawals']+=1
            box=g.inbox(desk);assert {(r['actor'],r['receipt']) for r in box}=={(k,live[k][0]) for k in live if current(k)}
            assert g.catalog()[0]['work']=='Print one proof' and not g.inbox('another desk')
print(dict(seen));print(f'Every step met the rules in {N} random cases')
