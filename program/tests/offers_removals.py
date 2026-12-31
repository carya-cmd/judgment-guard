"""Take the protections of the offers register out one at a time, in a temporary copy, and see whether the random check notices.
Two of them are enforced in two places, and both are removed.
Run from the archive folder: python -B tests/offers_removals.py"""
import shutil,subprocess,sys,tempfile
from pathlib import Path
R=Path(__file__).resolve().parents[1]
V=[('Permission to show the need','("active", "disclose", "safe")','("active", "safe")'),
('Clearance against identification','("active", "disclose", "safe")','("active", "disclose")'),
('The right audience','or a["audience"] != n["audience"]','or False'),
('An unknown earlier refusal','or a["refused"] is not False','or a["refused"] is True'),
('A refusal that stays final',('if not row or row["denied"]:','a.denied=1)'),('if not row:','a.denied=1 AND 0)')),
('A withdrawal that stays final','AND r.withdrawn IS NOT NULL))','AND 0))'),
('A preview that goes out of date',('or not at <= now < at + self.ttl','min(n["deadline"], at + self.ttl)'),('or False','n["deadline"]')),
('Only current offers in the inbox','if self._live(r, basis):','if basis:')]
missed=0
for name,a,b in V:
    with tempfile.TemporaryDirectory() as t:
        for d in('judgment_guard','tests'):shutil.copytree(R/d,Path(t)/d,ignore=shutil.ignore_patterns('__pycache__'))
        p=Path(t)/'judgment_guard'/'offers.py';s=p.read_text(encoding='utf8')
        for x,y in(zip(a,b) if type(a) is tuple else ((a,b),)):assert s.count(x)==1,name;s=s.replace(x,y)
        p.write_text(s,encoding='utf8')
        q=subprocess.run([sys.executable,'-B',str(Path(t)/'tests'/'offers_walk.py')],capture_output=True,text=True)
        found=q.returncode!=0 and 'AssertionError' in q.stderr;missed+=not found;print(('Caught  ' if found else 'MISSED  ')+name,flush=True)
assert not missed
print('Every removal was caught')
