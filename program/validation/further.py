"""Further comparisons on the stored appointment answers. Two were suggested by a review of version 0.1.0.
Run from the archive folder: python -B -m validation.further"""
import json,tempfile
from collections import Counter
from pathlib import Path
from judgment_guard import Guard
from .replay import D,act,choose,contract,read
menus={str(m['case']):m for m in json.loads((D/'menus.json').read_text())};C=Counter()
with tempfile.TemporaryDirectory() as t:
    g=Guard(Path(t)/'f.sqlite',clock=lambda:1800000000)
    for j,r in enumerate(read('classified')):
        a,b=float(r['A']),float(r['B'])
        if a==b:continue
        pick=r['order'][0 if a>b else 1];m=menus[r['case']]
        opts=[dict(id=k,label=k,start=60*m[k]['hour'],travel=m[k]['minutes'],available=True,provider=k,work='visit') for k in 'ES']
        grants=[dict(id=k,provider=k,work='visit',reply='yes') for k in 'ES'];one=[x for x in opts if x['id']==pick];yes=[x for x in grants if x['id']==pick]
        # The rival is missing from both lists. The register of permissions still names it.
        c=f'register{j}';contract(g,c,one,grants);s=choose(g,c,pick,r['goal'])
        assert s['state']=='held' and s['reason']=='missing_grant';C['both_lists_missing_register_intact_held']+=1
        if pick==r['expected']:continue
        # The person objects. Every source then sends a newer version with the same omission.
        c=f'same{j}';contract(g,c,one,yes);s=g.owner(c,'owner',{'op':'view'})
        s=act(g,c,s,'priority',priority=r['goal']);s=act(g,c,s,'preview',option=pick);s=act(g,c,s,'challenge');assert s['state']=='held'
        for ch in('catalog','witness'):g.feed(c,ch,version=2,origin=ch,until=2000000000,records=one)
        g.feed(c,'authority',version=2,origin='desk',until=2000000000,enabled=True,catalog_version=2,records=yes)
        s=g.owner(c,'owner',{'op':'view'});assert s['state']=='held' and not g.receipt(c)
        s=act(g,c,s,'resolve');s=act(g,c,s,'preview',option=pick);s=act(g,c,s,'confirm',ticket=s['ticket']);assert g.receipt(c)
        C['same_omission_repeated_after_objection_booked']+=1
print(json.dumps(C,indent=2))
assert C=={'both_lists_missing_register_intact_held':757,'same_omission_repeated_after_objection_booked':373}
