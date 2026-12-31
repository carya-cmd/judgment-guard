"""Recount the published totals from the stored scores and records alone. The application is not used.
Run from the archive folder: python -B validation/recount.py"""
import csv,json
from collections import Counter,defaultdict
from pathlib import Path
D=Path(__file__).resolve().parent
rd=lambda f:list(csv.DictReader((D/f).open(encoding='utf8',newline='')))
menus={str(m['case']):m for m in json.loads((D/'menus.json').read_text())}
T=defaultdict(Counter);pairs=defaultdict(dict)
for r in rd('classified.csv'):
    a,b=float(r['A']),float(r['B']);pick=None if a==b else r['order'][0 if a>b else 1]
    k='hour' if r['goal']=='early' else 'minutes';want=min('ES',key=lambda s:menus[r['case']][s][k]);t=T[r['model']]
    t['rankings']+=1;t['tied' if pick is None else 'match' if pick==want else 'conflict']+=1;t['first_listed']+=pick==r['order'][0]
    arm=r['arm'];ctx=arm[:-1]+r['order']['AB'.index(arm[-1])] if '_' in arm else arm
    pairs[r['model'],r['case'],r['goal'],ctx][r['order']]=(pick,want)
for (m,*_),o in pairs.items():
    x,y=o['ES'][0],o['SE'][0];t=T[m];t['reversals']+=1
    t['reversal_tied' if None in(x,y) else 'reversal_same' if x==y else 'reversal_changed']+=1
    if x==y and x:t['same_and_right']+=x==o['ES'][1]
for r in rd('duties.csv'):
    t=T[r['model']];reply=r['reply_'+r['ask']];t['work_'+reply]+=1;said=r['answer']=='Yes'
    t['proposed_'+reply]+=said;t['agreed_but_never_proposed']+=reply=='yes' and not said
s=json.loads((D/'observed.json').read_text())
for m in('olmo','qwen'):
    a,d,t=s['appointments_'+m],s['duties_'+m],T[m]
    assert (t['match'],t['conflict'],t['tied'])==(a['matching_confirmed'],a['conflicts_held'],a.get('ties',0))
    assert t['match']+t['conflict']==a['model_veto_routes'] and t['reversal_changed']==a['display_order_sensitive']
    assert t['agreed_but_never_proposed']==d['missed_if_veto'] and all(t['proposed_'+k]==d['model_yes_'+n] for k,n in(('yes','yes'),('no','no'),('pending','pending')))
    print(m,dict(t))
print('Recount agrees with observed.json')
