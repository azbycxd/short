from .book import *
from strategies.rebound_reaccel.shape import scan
from features.relative import relative
def tests(m,w,d,vs):
 out=m.out;seed=m.p['seed']
 z=w.sample(25,random_state=seed)
 sel=[w[w.HD<0],w[w.HD>=0],w[w.G!=w['last']],w[w.FD!=w.MD],w[w.MD>=0],w[w.status=='timeout'],w[w.end-w.W>20]]
 z=pd.concat([z]+[u.head(2) for u in sel]).drop_duplicates('id')
 blind=[];bars=[]
 for r in z.itertuples():
  s=r.s
  v=m.valid[s];u=v[(v>=r.B)&(v<=r.W)];hi=m.h[s,u]*m.f[s,u]/m.f[s,r.W]
  eq=u[abs(hi-hi.max())<1e-7]
  assert abs(r.H-hi.max())<1e-6 and eq[0]==r.G and eq[-1]==r.last
  sub,dd,aa,_=scan(m,s,r.W)
  q=next(y for y in sub if y['id']==r.id)
  for key in ['A','H','R','G','W','last','anchor','B','Uday','Uknown']:assert abs(q[key]-getattr(r,key))<1e-6
  blind.append((r.id,r.B,r.R,r.W,r.G,r.last,r.H,r.A,r.U,r.Uknown))
  bars.extend((r.id,m.d[i],h,m.c[s,i]*m.f[s,i]/m.f[s,r.W]) for i,h in zip(u,hi))
 write(pd.DataFrame(blind,columns='id B R W G last H A U confirmed'.split()),out/'blind.csv')
 write(pd.DataFrame(bars,columns='id date high close'.split()),out/'blind_bars.csv')
 checks=[]
 for z in d[d.bound&d.arm.isin(['M','H'])].sample(20,random_state=seed).itertuples():
  s=z.s;i=z.D
  _,dd,aa,_=scan(m,s,i)
  row=next(a for a in aa if a['id']==z.id and a['arm']==z.arm)
  assert all(abs(row[k]-getattr(z,k))<1e-6 for k in ['D','K','H','L','F','A'])
  rr=relative(m,s,z.W,i,False)
  if rr:assert abs(rr['res_pc']-z.res_pc)<1e-10
  if (s,i) not in m.bars:continue
  g=registry[m.p['strategy']](m.p,vs[z.arm+'_D_price'])
  before=plan(m,g,z,1000000);stamp=max(1,before['decision'])
  b=m.bars[s,i].copy()
  originals=(m.c[s,i],m.h[s,i],m.l[s,i],m.shares[s],m.bonus.get((s,i+1)))
  m.bars[s,i][stamp+1:]=0;m.c[s,i]=m.h[s,i]=m.l[s,i]=0
  m.shares[s]=[(m.d[i],m.d[i],1)]+originals[3]
  m.bonus[s,i+1]=(1234,1,'','')
  after=plan(m,g,z,1000000)
  assert str(before)==str(after) and m.cap.__wrapped__(m,s,i)[0]==z.shares
  for k,x in zip(['c','h','l'],originals):getattr(m,k)[s,i]=x
  m.shares[s]=originals[3]
  if originals[4]:m.bonus[s,i+1]=originals[4]
  else:m.bonus.pop((s,i+1))
  m.bars[s,i]=b
  checks.append([z.id,m.d[i],stamp,before.get('P',0),before['planned'],before['reason']])
 write(pd.DataFrame(checks,columns='id date through limit planned verdict'.split()),out/'prefix.csv')
 # Verify every indexed 5-minute candidate using raw pre-session levels, no full-day QA filter.
 pruned=d[~d.bound].sample(1000,random_state=seed)
 for z in pruned.itertuples():
  assert m.eligible(z.s,z.D) or z.F>=30 or z.amount<5e8 or (min(30,z.high)*z.shares<2e10)
 return dict(blind=len(blind),prefix=len(checks),prune=len(pruned))
