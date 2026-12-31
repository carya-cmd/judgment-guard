"""Draw Figures 1, 2 and 3. Drawn with matplotlib 3.11.2 and the free Libre Caslon Text fonts, which the script looks for in the
user's font folder. Without them it falls back to another face. Run: python figures.py [archive folder] [output folder]
Figure 1 uses the Texas counts in Gounder (2026). Figure 2 is counted from the stored choices. Figure 3 reads results/series.json in the folder above."""
import sys,json
from pathlib import Path
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib import font_manager
for d in(Path.home()/'.fonts',Path.home()/'Library'/'Fonts'):
    for p in d.glob('LibreCaslon*.ttf'):font_manager.fontManager.addfont(str(p))
A=Path(sys.argv[1]);O=Path(sys.argv[2]);O.mkdir(exist_ok=True,parents=True)
M='#7A1F2B';G='#B9B4AE';D='#6B6B6B'
plt.rcParams.update({'font.family':['Libre Caslon Text','DejaVu Serif'],'font.size':9,'savefig.dpi':400})
def blank(w,h):
    f=plt.figure(figsize=(w,h));a=f.add_axes([0,0,1,1]);a.set_xlim(0,w);a.set_ylim(0,h);a.axis('off');return f,a
def hundred():
    n=round(100*570/(570+31));assert n==95
    f,a=blank(4.6,1.72);w=.2
    for i in range(100):
        on=i<n;a.add_patch(Rectangle((.3+(i//5)*w+.015,1.42-(i%5)*w-w+.015),w-.03,w-.03,fc=M if on else 'white',ec=M if on else '#8A847D',lw=.7))
    a.text(.315,.2,'95 who said yes, and were heard',va='center_baseline',fontsize=8.7)
    a.text(4.285,1.58,'5 who said no',ha='right',va='center_baseline',fontsize=8.7)
    return f
def followed():
    rd=lambda p:[json.loads(l) for l in (A/p).read_text(encoding='utf8').splitlines()]
    R={r['id']:r['arm'] for r in rd('transfer/requests.jsonl')};K={k['id']:k for k in rd('transfer/key.jsonl')};g={}
    for r in rd('transfer7b/answers.jsonl'):
        k=K[r['id']];g.setdefault((R[r['id']],k['product'],k['order']),{})[k['operation']]=(r['choice']=='A')==(k['order']==0)
    f,a=blank(6.2,1.42);w=.147;x0=1.48
    for y,arm,t in((.98,'length','Vague descriptions'),(.38,'specific','Plain descriptions')):
        v=[s for k,s in g.items() if k[0]==arm];n=sum(s=={'replace':True,'retain':False} for s in v)
        assert len(v)==32 and n+sum(s['replace']==s['retain'] for s in v)==32
        a.text(.02,y,t,va='center_baseline')
        for i in range(32):a.add_patch(Rectangle((x0+i*w+.012,y-.12),w-.024,.24,fc=M if i<n else 'white',ec=M if i<n else '#8A847D',lw=.7))
        a.text(x0+.01,y-.25,{1:'1 followed her',16:'16 followed her'}[n],va='center_baseline',fontsize=8.2,color=M)
        a.text(x0+32*w-.01,y-.25,{1:'31 stayed the same',16:'16 took the second search listed'}[n],ha='right',va='center_baseline',fontsize=8.2,color=D)
    return f
def reach():
    p=[q for q in (A/'results/series.json',A.parent/'results/series.json') if q.is_file()][0];S=json.loads(p.read_text(encoding='utf8'))
    rows=(('goal','The appointment she wants'),('conflict','The time to be home'),('way_out','Another way to do both'),('copy','The use of a copy'),('pairing','The file a shop accepts'),('idle','The shop at risk'),('refusal','The backup’s arrival'),('revision','The change to a rule'))
    f=plt.figure(figsize=(6.2,3.15));a=f.add_axes([.285,.2,.69,.77]);n=len(rows)
    for i,(k,t) in enumerate(rows):
        y=n-1-i;a.plot([0,100],[y,y],color='#E4DED6',lw=.6,zorder=0)
        for m,mk,dy in (('OLMo 2 1B','o',.15),('Qwen2.5 1.5B','s',-.15)):
            g=S[k]['models'][m];a.plot(100*g['right']/g['of'],y+dy,mk,ms=5.4,mfc='white',mec='#8A847D',mew=1,clip_on=False,zorder=3);a.plot(100*g['followed']/g['decided'],y+dy,mk,ms=5.4,mfc=M,mec=M,mew=1,clip_on=False,zorder=4)
    a.set_yticks(range(n));a.set_yticklabels([t for _,t in rows][::-1]);a.set_ylim(-.6,n-.4);a.set_xlim(0,100);a.set_xticks([0,25,50,75,100]);a.set_xticklabels(['0%','25%','50%','75%','100%'])
    for s in('top','right','left'):a.spines[s].set_visible(False)
    a.spines['bottom'].set_color('#999999');a.tick_params(length=0,pad=7)
    h=[plt.Line2D([],[],marker=mk,ls='',ms=5.4,mfc=c,mec=e,mew=1) for c,e in(('white','#8A847D'),(M,M)) for mk in 'os']
    f.legend(h,['OLMo 2, right','Qwen2.5, right','OLMo 2, followed','Qwen2.5, followed'],loc='lower center',ncol=4,frameon=False,fontsize=8.2,handletextpad=.2,columnspacing=1.6,bbox_to_anchor=(.52,-.015))
    return f
if __name__=='__main__':
    for n,g in((1,hundred),(2,followed),(3,reach)):g().savefig(O/f'figure{n}.png')
