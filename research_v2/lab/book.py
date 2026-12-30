from .entry import *
from .holding import holding
from core.data import pd,collections,write
def periods(m):
 p=m.p
 return {k:(int(m.d.searchsorted(a)),int(m.d.searchsorted(b,'right')-1)) for k,(a,b) in dict(train=p['train'],select=p['select'],review=p['review'],extension=(p['extension_from'],m.d[-1]),whole=(p['train'][0],m.d[-1])).items()}
def public(r):return {k:v for k,v in r.items() if not k.startswith('_')}
def detail(r,tag,store):
 meta=dict(**tag,id=r['id'],code=r['code'],buy=r['day'])
 for field in ['opens','closes']:
  store[field].extend([dict(**meta,**a) for a in r['_'+field]])
 for field,cols in [('sales','i j price q net ref volume lower'),('rights','i gross tax add pay notice'),('path','i received div q mark lock')]:
  store[field].extend([dict(**meta,**dict(zip(cols.split(),a))) for a in r['_'+field]])
def portfolio(m,agent,groups,seg,name,store):
 v=agent.v;cash=int(v['cash']*100);start,end=periods(m)[seg]
 nav=[];wait=[];current=None;lookup={};first='';due=0;capital=cash
 orders=[];fills=[];tag=dict(variant=name,segment=seg)
 def note(a):
  nonlocal first
  if '?' in a['reason'] and not first:first=a['id']+' '+m.d[a['day']]+' '+endtime(a['decision'])
  orders.append(dict(**tag,**public(a)))
 for i in range(start,end+1):
  release=-3;chosen='';equity=cash+due
  if current:
   if current['exit_day']==i:
    release=max(0,current['exit_j'])
    cash+=current['sold']-(current['fees']-(current['paid']-current['q']*current['price']))
    credit=sum(amount-tax for day,amount,tax,_,pay,_ in current['_rights'] if day<=i and pay and pay<=m.d[i])
    cash+=credit;due+=current['div']-credit;equity=cash+due
    current=None
   else:
    release=99
    _,rec,div,q,price,_=lookup[i]
    equity=cash+rec+div+q*price+due
  batch=[]
  if v['stage']=='D':
   for z in groups.get(i,[]):
    if z.W<start:continue
    a=plan(m,agent,z,cash if release<99 else nav[-1][6])
    if a['reason']:note(a)
    else:batch.append(a)
  else:
   for z,a in wait:
    a=recheck(m,agent,z,a,cash if release<99 else nav[-1][6])
    if a['reason']:note(a)
    else:batch.append(a)
  for a in sorted(batch,key=lambda a:(a['decision'],-a['prior'] if isfinite(a['prior']) else np.inf,a['code'])):
   if a['decision']<release:
    note(dict(a,reason='occupied',by=chosen or 'prior'));continue
   r=execute(m,agent,a,cash)
   note(r);chosen=a['id'];release=r.get('confirmed',a['decision']+1)
   if not r['q']:
    if r['reason']=='report?':release=99
    continue
   release=99
   r=holding(m,agent,r,end,True)
   assert r['paid']<=cash
   cash-=r['paid']
   if r['unknown'] and not first:first=r['id']+' '+r['unknown']
   fills.append(dict(**tag,**public(r)));detail(r,tag,store)
   current=r;lookup={x[0]:x for x in r['_path']}
  if current:
   _,rec,div,q,price,lock=lookup[i]
   mark=cash+rec+due+div+q*price
   credit=sum(amount-tax for day,amount,tax,_,pay,_ in current['_rights'] if day<=i and pay and pay<=m.d[i])
   nav.append((i,cash+rec+credit,0,due+div-credit,q,price,mark,current['id'],lock))
  else:
   mark=cash+due;nav.append((i,cash,0,due,0,0,mark,'',''))
  wait=[]
  if v['stage']!='D':
   for z in groups.get(i,[]):
    if z.W<start:continue
    a=plan(m,agent,z,mark)
    if a['reason']:
     if a['reason'].endswith('?') and not first:first=z.id+' '+m.d[i]+' 15:00'
     store['plans'].append(dict(**tag,**a))
    elif i<end:wait.append((z,a))
    else:store['plans'].append(dict(**tag,**dict(a,reason='cut')))
 store['orders'].extend(orders);store['fills'].extend(fills)
 store['nav'].extend([(name,seg,*a) for a in nav])
 y=np.array([capital]+[a[6] for a in nav],dtype=np.int64);peaks=np.maximum.accumulate(y)
 idx=int(np.argmax(1-y/peaks));back=np.flatnonzero(y[idx:]>=peaks[idx])
 closed=[r for r in fills if r['exit_day']>=0];pnl=[r['pnl'] for r in closed]
 pos=[];streak=worst=erased=wipe=flip=0;bal=capital;active=sum(bool(a[7]) for a in nav)
 for j,pr in enumerate(pnl):
  if pr<0:
   rem=-pr;n=0;part=0
   for x in reversed(pos):
    if rem<x:part=rem/x;break
    n+=1;rem-=x
   erased=max(erased,n);streak+=1;worst=max(streak,worst)
   five=sum(max(x,0) for x in pnl[j-5:j]) if j>=5 else 0
   wipe+=int(0<five<=-pr);flip+=int(bal>capital>bal+pr)
   store['erased'].append(dict(**tag,id=closed[j]['id'],n=n,partial=part,prior5=five,before=bal,after=bal+pr))
  else:
   if pr>0:pos.append(pr)
   streak=0
  bal+=pr
 assert y[-1]-capital==sum(pnl)+(current['mark'] if current else 0),(name,seg,y[-1]-capital,sum(pnl))
 count=sum(a['reason'] not in ['occupied','no_lot','expensive'] and 'confirmed' in a for a in orders)
 return dict(**tag,net=y[-1]-capital,nav=y[-1],realized=sum(pnl),open=int(bool(current)),n=len(closed),orders=count,filled=len(fills),rate=len(fills)/count if count else np.nan,dd=1-y[idx]/peaks[idx],trough=m.d[start+idx-1] if idx else '',recover=int(back[0]) if len(back) else -1,occupied=active,empty=len(nav)-active,missed=sum(a['reason']=='occupied' for a in orders),worst=min(pnl,default=None),es=np.mean(sorted(pnl)[:math.ceil(len(pnl)*.05)]) if pnl else None,streak=worst,erased=erased,prior5=wipe,flip=flip,without3=y[-1]-capital-sum(sorted(pos,reverse=True)[:3]),first_gap=first,visible_worst=min((r['worst'] for r in fills),default=0))
import math
def independent(m,agent,zs,name,store,deep=True):
 v=agent.v;capital=int(v['cash']*100);out=[];trades={}
 for z in zs:
  a=plan(m,agent,z,capital)
  if not a['reason']:
   if a['day']>=m.n:a['reason']='cut'
   elif v['stage']!='D':a=recheck(m,agent,z,a,capital)
  if not a['reason']:a=execute(m,agent,a,capital)
  if a['q']:
   a=holding(m,agent,a,m.n-1,deep)
   trades[a['id']]=a
   detail(a,dict(variant=name,segment='ind'),store)
  out.append(dict(variant=name,**public(a)))
 return out,trades
def savebook(out,store):
 for key,rows in store.items():
  x=pd.DataFrame(rows,columns='variant segment i cash frozen due q px nav id lock'.split() if key=='nav' else None)
  if key in ('orders','plans','ind','fills') and len(x):
   x['decision_at']=x.day.where(x.decision!=47,x.D).astype(str)+'/'+x.decision.astype(str)
   x['available_at']=x.decision_at
   x['strategy_id']='rebound_reaccel';x['strategy_version']='1.0'
   x['run_id']='01/'+x['variant']+('/'+x.segment if 'segment' in x else '/ind')
  write(x,out/(key+'.parquet'))
