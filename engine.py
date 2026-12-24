from events import *
from dataclasses import dataclass
import csv
POST=md['2026-07-06']
def cents(p):return math.floor(p*100+.5000001)/100
def floorpx(p):return math.floor(p*100+.0000001)/100
def up(pc):return cents(pc*1.10)
def down(pc):return cents(pc*.90)
def fees(p,q,i,sell=False,bp=5):
 v=p*q
 return tuple(map(cents,(max(v*.00025,5), v*(.00002 if dates[i]<'2022-04-29' else .00001),v*(.001 if dates[i]<'2023-08-28' else .0005) if sell else 0,v*bp/10000)))
def cost(p,q,i,bp=5):return cents(p*q+sum(fees(p,q,i,False,bp)))
def net(p,q,i,bp=5):return cents(p*q-sum(fees(p,q,i,True,bp)))
def lots(cash,budget,P,S,i,bp=5):
 if not 0<S<P:return 0
 q=100*int(min(cash/P,budget/(P-S))//100)
 while q>0 and (cost(P,q,i,bp)>cash+1e-7 or cost(P,q,i,bp)-net(S,q,i,bp)>budget+1e-7):q-=100
 return q
def alarm(o,h,pc):return o<h-1e-7 or o<=pc*.98+1e-7
def repaired(p,h,pc):return p>=h-1e-7 and p>pc*.98+1e-7
def post(i,halt,queue):return 'unavailable' if i<POST else 'halt' if halt else 'verified' if queue else 'unknown'
def reached(hi,lo,U,H):
 if not np.isfinite(U):return 'no_U'
 return 'both' if hi>=U and lo<H else 'U' if hi>=U else 'fail' if lo<H else ''
def hh(j):
 m=(570+j*5) if j<24 else (780+(j-24)*5)
 return '%02d:%02d'%(m//60,m%60)
def endtime(j):return '11:30' if j==23 else hh(j+1)
class Book:
 def __init__(self,minutes=True,until=None):
  self.ev=pd.read_parquet(D/'features.parquet')
  x=getmarket()
  self.last=int(x.i.max()) if until is None else until
  self.x=x[x.i<=self.last]
  self.ev=self.ev[(self.ev.W<=self.last)&(self.ev['T']<=self.last)].copy()
  self.codes=list(x.code.unique());self.num={k:i for i,k in enumerate(self.codes)}
  self.pos=np.full((len(self.codes),len(dates)),-1,np.int32)
  self.pos[self.x.code.map(self.num).to_numpy(),self.x.i.to_numpy()]=np.arange(len(self.x))
  self.val=self.x[['open','high','low','close','preclose','volume','amount','isST','f']].to_numpy()
  self.bonus={(z.code,md[z.date]):(z.cash,z.stock) for z in pd.read_parquet(D/'bonus.parquet').itertuples() if z.date in md}
  self.bars={};self.reject=[];self.got=set()
  if minutes:self.loadmin()
 def day(self,c,i):
  if i<0 or i>self.last:return None
  j=self.pos[self.num[c],i]
  return self.val[j] if j>=0 else None
 def loadmin(self):
  for p in sorted((D/'min').glob('*.csv.gz')):
   c,start,end=p.name[:-7].split('_');self.got.add((c,start,end))
   with gzip.open(p,'rt') as f:
    next(f)
    rows=np.fromstring(''.join(a[11:]+',' for a in f if len(a)>20).replace('\n',''),sep=',')
   if not len(rows):continue
   rows=rows.reshape(-1,7)
   for a in np.split(rows,np.flatnonzero(np.diff(rows[:,0]//1e9))+1):
    stamp=str(int(a[0,0]))[:8];day=stamp[:4]+'-'+stamp[4:6]+'-'+stamp[6:]
    if day not in md:continue
    i=md[day];x=self.day(c,i)
    if x is None:continue
    times=np.rint((a[:,0]%1e9)/1e5).astype(int)
    if len(a)!=48 or not np.array_equal(times,BARTIMES):self.reject.append((c,day,'clock'));continue
    b=a[:,1:]
    if abs(x[3]-b[-1,3])>.005 or abs(x[1]-max(b[:,1]))>.005 or abs(x[2]-min(b[:,2]))>.005 or abs(x[0]-b[0,0])>.005 or np.any(b[:,4:]<0):
     self.reject.append((c,day,'OHLC'));continue
    if (c,i) in self.bars:assert np.array_equal(self.bars[c,i],b)
    self.bars[c,i]=b
 def active(self):
  return [z for z in self.ev.itertuples() if z.T>=0 and z.st==0 and z.lo<=30.000001 and z.H<30 and (z.amt>=5e8 or (z.T>=POST and z.prevamt>=5e8)) and np.isfinite(z.shares) and z.shares*min(30,z.hi)>=2e10-1]
BARTIMES=np.array([int(endtime(i).replace(':','')) for i in range(48)])
def intraday(b,z,delay=0):
 # Bar zero includes the auction. Use its turnover, never use it as a complete continuous trigger.
 m=b.bars.get((z.code,z.T))
 if m is None:return {'status':'minute?'}
 cum=m[:,5].cumsum()
 for j in range(1,47):
  p=m[j,3]
  if not (p>z.H+1e-7 and p<=30 and p*z.shares>=2e10-1 and cum[j]>=5e8 and m[j,4]>0 and p<up(z.ref)-1e-7):continue
  P=floorpx(min(p*1.005,30,up(z.ref)-.01))
  k=j+1+delay
  vol=[b.bars[z.code,d][:j+1,4].sum() for d in range(z.T-5,z.T) if (z.code,d) in b.bars]
  r={'signal_time':endtime(j),'signal_px':p,'amount_at_signal':cum[j],'samevol':m[:j+1,4].sum()/np.mean(vol) if len(vol)==5 and min(vol)>0 else np.nan,'P':P,'k':k}
  if k>=47:return dict(r,status='too_late')
  return dict(r,status='order')
 return {'status':'no_signal'}
def order(b,z,kind='next',cash=10000,risk=.01,bp=5):
 t=z.T;code=z.code;intra=kind.startswith('intra');postbuy=kind=='post';i=t if intra or postbuy else t+1
 r=dict(id=z.id,code=code,W=z.W,T=t,buy=i,kind=kind,budget=cents(cash*risk),cash=cash,bp=bp,status='order',H=z.H,A=z.A,U=z.U,q=0)
 if not intra and z.pool!='signal':return dict(r,status=z.pool)
 if i>b.last:return dict(r,status='censored')
 x=b.day(code,i)
 if x is None:return dict(r,status='halt_or_missing')
 o,hi,lo,cl,pc,vol,amt,st,f=x
 if st!=0:return dict(r,status='ST_or_unknown')
 if not pc>0:return dict(r,status='ref?')
 if intra:
  r.update(intraday(b,z,int(kind=='intra_lag')))
  if r['status']!='order':return r
  P=r['P'];px=b.bars[code,t][r['k'],0];time=hh(r['k'])
 elif postbuy:
  if t<POST:return dict(r,status='unavailable')
  if cl>=up(pc)-1e-7:return dict(r,status='limit_up')
  P=px=cl;time='15:05+';r.update(signal_time='15:01',k=48)
 else:
  fac=pc/z.C
  for key in ['A','U','H']:r[key]*=fac
  P=floorpx(min(30.,pc*1.01,up(pc)-.01));px=o;time='open';r.update(signal_time='09:15',k=-1)
 S=floorpx(r['H']-r['A'])
 q=lots(cash,r['budget'],P,S,i,bp)
 r.update(P=P,S=S,plan_q=q,space=100*(r['U']/P-1) if P>0 else np.nan)
 if not (0<S<P):return dict(r,status='invalid_S')
 if not q:return dict(r,status='cannot_lot',unit_open=o,unit_close=cl)
 spend=cost(P,q,i,bp);loss=cents(spend-net(S,q,i,bp));u=r['U']
 profit=cents(net(floorpx(u),q,i,bp)-spend) if np.isfinite(u) else np.nan
 r.update(loss=loss,room=profit,ratio=profit/loss if loss>0 else np.nan,
  shock=cents(spend-net(max(.01,floorpx(S-r['A'])),q,i,bp)),locked_shock=cents(spend-net(down(down(S)),q,i,bp)),reserved=spend)
 if intra:
  bar=b.bars[code,t][r['k']]
  if px>P+1e-7:return dict(r,status='above_limit')
  q=min(q,int(bar[4]*.01//100)*100)
  if q<=0:return dict(r,status='thin')
 elif not postbuy:
  if px>P+1e-7:
   if kind=='residual' and lo<=P and o<up(pc):px=P;time='continuous?';r['k']=48
   else:return dict(r,status='above_limit')
  if abs(px-P)<1e-7 and kind not in ['equal','residual']:return dict(r,status='equal?')
 if px>=up(pc)-1e-7 or px<down(pc)-1e-7:return dict(r,status='limit_or_exception')
 if kind=='half_fill' and q>=200:q=(q//200)*100
 amount=cost(px,q,i,bp)
 return dict(r,q=q,price=px,paid=amount,buy_fee=sum(fees(px,q,i,False,bp)),fill_time=time,status='filled',belowH=px<r['H']-1e-7)
def open_ok(x,i=0):
 if x is None:return False
 o,hi,lo,c,pc,v,amt,st,f=x
 line=cents(pc*(.95 if st==1 and i<POST else .90))
 return o>line+1e-7 and v>0
def allowed_bar(bar,x,q,i=0):
 return bar[4]*.01>=q and bar[0]>cents(x[4]*(.95 if x[7]==1 and i<POST else .9))+1e-7
def run(b,r,rule='base',mode='daily',end=None,detail=False):
 if not r.get('q'):return r.copy()
 start=r['buy'];t=r['T'];end=b.last if end is None else min(end,b.last)
 code=r['code'];bp=r['bp'];paid=r['paid'];q=r['q'];p=r['price']
 f0=b.day(code,start)[8];line=r['H']*f0;best=-1;count=0;locked='';cashdiv=0;last=p;bars=[];alerts=[];path={};peak=-np.inf;touch='';unknown=[];block=0
 trig=-1;signal='';trigger_px=None;first=-1
 def finish(i,px,why,clock):
  rec=net(px,q,i,bp);pnl=cents(rec+cashdiv-paid)
  return dict(r,sell=i,sell_px=px,sell_q=q,sell_time=clock,why=why,pnl=pnl,received=rec,sell_fee=sum(fees(px,q,i,True,bp)),dividend=cashdiv,
    trigger=trig,trigger_time=signal,trigger_px=trigger_px,mark=pnl,openpos=False,block=block,touch=touch,peak=max(peak,pnl),giveup=max(peak-pnl,0),duration=i-start+1,unknown='|'.join(sorted(set(unknown))),_path=path,_alerts=alerts,_bars=bars)
 for i in range(start,end+1):
  x=b.day(code,i)
  if i>start and (code,i) in b.bonus:
   div,split=b.bonus[code,i]
   cashdiv=cents(cashdiv+cents(q*div*.8))
   if split>0:
    q=int(math.floor(q*(1+split)+.5));unknown.append('stock_tax_timing')
  if x is None:
   if locked:block+=1
   path[i]=cents(last*q+cashdiv-paid);continue
  o,high,low,cl,pc,v,amt,st,f=x
  if i>start and abs(last-pc)>.011 and (code,i) not in b.bonus:unknown.append('rights?')
  last=cl;H=r['H']*f0/f;U=r['U']*f0/f
  m=b.bars.get((code,i));can=i>start
  if can and first<0:first=i
  if can and (rule=='nextday' or (rule=='T3' and i>=t+3)) and not locked:
   locked=rule;trig=i-1;signal='prior';trigger_px=None
  if can and locked:
   if open_ok(x,i):return finish(i,o,locked,'open')
   block+=1
   if m is not None and mode!='daily':
    for j in range(1,47):
     if allowed_bar(m[j],x,q,i):return finish(i,m[j,0],locked,hh(j))
   path[i]=cents(q*cl+cashdiv-paid);continue
  if can and open_ok(x,i):peak=max(peak,net(o,q,i,bp)+cashdiv-paid)
  cur=cents(net(cl,q,i,bp)+cashdiv-paid)
  if i==start and r['kind']=='post':
   path[i]=cents(q*cl+cashdiv-paid);best=cl*f;continue
  if can:
   gap=(o/pc-1)*100
   alerts.append(dict(id=r['id'],i=i,first=i==first,opened=o,H=H,prev=pc,gap=gap,gap_yuan=cents((o-pc)*q),from_cost=cents(net(o,q,i,bp)+cashdiv-paid),close=cl,alert=alarm(o,H,pc),repair=repaired(m[2,3],H,pc) if m is not None else None,
     earliest=m[1,0] if m is not None and allowed_bar(m[1],x,q,i) else None,shares=q))
  if mode!='daily' and rule not in ('T3','nextday','raw'):
   if m is None:unknown.append('minute?')
   else:
    j0=0 if can else max(0,r['k'])
    for j in range(j0,47):
     if locked and can and allowed_bar(m[j],x,q,i):return finish(i,m[j,0],locked,hh(j))
     if locked:continue
     if net(m[j,3],q,i,bp)+cashdiv-paid<=-r['budget']+1e-7 or (can and j==0 and net(o,q,i,bp)+cashdiv-paid<=-r['budget']+1e-7):
      locked='hard5'
     elif can and alarm(o,H,pc) and ((mode=='fast' and j==0) or (mode=='repair' and j==2 and not repaired(m[2,3],H,pc))):locked=mode
     if locked:trig=i;signal=endtime(j);trigger_px=m[j,3] if locked!='fast' else o
  if not touch and (can or not r['kind'].startswith('intra')):
   touch=reached(high,low,U,H)
  new=cl*f>best+1e-7
  count=0 if new else count+1
  best=max(best,cl*f)
  if not locked and rule not in ['T3','nextday']:
   if rule!='raw' and cur<=-r['budget']+1e-7:locked='hardC'
   elif cl*f<line-1e-7:locked='H' if cl<H-1e-7 else 'protect'
   elif rule in ('time1','time2','time3','both') and count>=(2 if rule=='both' else int(rule[-1])):locked='time'
   elif i>=start+10:locked='cap'
   if locked:trig=i;signal='15:00';trigger_px=cl
  if detail:bars.append(dict(id=r['id'],i=i,close=cl,H=H,held=cl>=H-1e-7,new=new,stale=count,line=line/f,profit=cur,locked=locked,shares=q))
  if rule in ['protect','both'] and cur>0 and new:line=max(line,low*f)
  path[i]=cents(q*cl+cashdiv-paid)
 return dict(r,sell=-1,pnl=np.nan,mark=path[end],openpos=True,block=block,touch=touch,trigger=trig,trigger_time=signal,trigger_px=trigger_px,why=locked or 'holding',duration=end-start+1,dividend=cashdiv,unknown='|'.join(sorted(set(unknown))),_path=path,_alerts=alerts,_bars=bars)
