"""Replay a frozen fill. The agent sees one end label at a time, never the path."""
from core.replay import *
from core.data import np
from strategies.rebound_reaccel import alarm,protect,eps
from features.relative import relative
def holding(m,agent,a,end,detail=False,forced=None,once=None):
 v=agent.v;bp=v['bp'];cap=v['cap'];s=a['s'];start=a['day'];base=m.f[s,start]
 q=a['q'];paid=a['paid'];price=a['price'];at=a['confirmed']
 daily=v['stage']=='daily';fixed=v.get('fixed')
 p=NS(F=a['F'],H=a['H'],U=a['U'],J=(a['J']/100 if a['J']>0 else np.inf),L=a['L'],risk=a['budget'],best=price/100,stale=0)
 mark=price;mul=1;div=gross=tax=proceeds=sold_value=0
 pending='';trigger=-1;trigger_j=-3;extra='';count=blocked=0
 path=[];opens=[];closes=[];sales=[];rights=[];unknown=set();peak=None;paper=None;worst=0
 high=None;retraced=None;can_raise=False;new_high=None;first_open=None
 first_alarm=None;buy_close=None;ratio=1;last_extra=None;ambiguous=False
 def state(i,j,px,hi,stage):
  nonlocal pending,trigger,trigger_j,extra
  x=AsOf((i,j),dict(px=px,hi=hi,net=net(px),stage=stage))
  y=agent.assess(p,x);reasons=agent.exit(p,y,x)
  if not pending and reasons:
   pending=reasons[0];extra='|'.join(reasons[1:]);trigger=i;trigger_j=j
  return y
 def net(px):
  return proceeds+div+sell(tick(px),q,d,bp)-paid
 def fill(n,px,j,ref,vol):
  nonlocal q,proceeds,sold_value,peak
  if not n:return
  assert i>start and n<=q
  if n==q:peak=max(net(px),peak if peak is not None else -10**10)
  amount=tick(px)*n;received=sell(tick(px),n,d,bp)
  proceeds+=received;sold_value+=amount;q-=n
  sales.append((i,j,tick(px),n,received,ref,vol,lower))
 def result():
  closed=not q;profit=proceeds+div-paid if closed else None
  sf=price*a['q'];day1=(buy_close-price)*a['q'] if buy_close else None
  gap=(first_open-buy_close*a['q']) if first_open is not None and day1 is not None else None
  later=sold_value-sf-day1-gap if closed and gap is not None else None
  fees=paid-sf+sold_value-proceeds
  if later is not None:assert day1+gap+later+div-fees==profit
  return dict(a,exit_day=i if closed else -1,exit_j=sales[-1][1] if closed else -1,trigger=trigger,trigger_j=trigger_j,why=pending or 'held',extra=extra,
   pnl=profit,mark=proceeds+div+mark*q-paid,qty_end=q,div=div,divgross=gross,divtax=tax,sold=sold_value,fees=fees,day1=day1,gap=gap,later=later,
   duration=i-start+1,blocked=blocked,unknown='|'.join(sorted(unknown)),peak=peak,unavailable_peak=paper,worst=worst,overlap=ambiguous,
   _path=path,_closes=closes,_opens=opens,_sales=sales,_rights=rights)
 for i in range(start,end+1):
  d=m.d[i];k=s,i;can=i>start;p.days=i-start+1
  if can and k in m.bonus:
   cash,split,pay,n=m.bonus[k]
   gain=tick(cash*q);withheld=ratio_int(gain,5)
   gross+=gain;tax+=withheld;div+=gain-withheld
   add=int(q*split+.5);q+=add
   rights.append((i,gain,withheld,add,pay,n))
   if add:unknown.add('split_listing_tax')
  if can and not pending and ((fixed and i>=start+fixed) or (forced and i>=forced)):
   pending='fixed' if fixed else 'fork';trigger=i-1;trigger_j=47
  if not m.ok[k]:
   if m.trade[k]!=0:unknown.add('delist_or_missing')
   blocked+=int(bool(pending))
   if p.days>=v.get('maxdays',m.p['max_holding_market_days']) and not pending and not fixed:pending='expiry';trigger=i;trigger_j=47
   path.append((i,proceeds,div,q,mark,'stale'));continue
  o=m.o[k];p.pc=m.pc[k]
  lower,upper=limits(p.pc,m.st[k],d)
  if can:
   if abs(mark/100-p.pc)>.011 and k not in m.bonus:unknown.add('rights?')
   ratio=m.f[k]/base;fac=mul/ratio
   for field in ['F','H','U','J','L','best']:setattr(p,field,getattr(p,field)*fac)
   if high is not None:high*=fac
   if retraced is not None:retraced*=fac
   mul=ratio
   if first_open is None:first_open=tick(o)*q
  bars=m.bars.get(k)
  if can and pending:
   n=sellable(q,[o],cap,lower,0,d,True)
   if n:
    fill(n,o,-1,lower,-1)
    return result()
   blocked+=1
  if can and not pending and tick(o)>lower:peak=max(net(o),peak if peak is not None else -10**10)
  if not fixed and not daily:
   if bars is None:unknown.add('hold5?')
   else:
    mode=v.get('alarm','repair')
    if once:mode=once if first_alarm is None else 'repair'
    watch=False;breach=None;checked=False;first_tick=False;warn=False
    for j in range(0 if can else at,47):
     bar=bars[j]
     if not np.isfinite(bar).all() or bar[2]<=0:
      unknown.add('hold5?');continue
     if bar[4]<=0:continue
     if pending and can and j>0:
      ref=tick(bars[j-1,3]) if np.isfinite(bars[j-1,3]) else 10**9
      n=sellable(q,bar,cap,lower,ref,d)
      if n:
       fill(n,bar[0],j,ref,int(bar[4]))
       if q==0:return result()
      else:blocked+=1
      continue
     if pending:continue
     if can and not first_tick:
      first_tick=True
      state(i,j,o,o,'open')
      below=o<p.F-eps;gap=o/p.pc-1;big=gap<=m.p['opening_gap_alarm']+eps
      watch=not pending and (below or (big and not v.get('line_only')))
      if watch and first_alarm is None:first_alarm=i
      op=dict(i=i,j=j,first=i==start+1,gap=gap,below=below,big=big,watch=watch,first_alarm=watch and i==first_alarm,open=o,prev=p.pc,F=p.F,gap_fen=(tick(o)-tick(p.pc))*q,from_cost=net(o),from_peak=net(o)-(peak if peak is not None else 0),q=q,mode=mode)
      opens.append(op)
      if watch and mode=='fast':state(i,j,o,o,'alarm')
     if can and j>0 and tick(bar[0])>lower and bar[4]*cap>=q:
      peak=max(peak if peak is not None else -10**10,net(bar[0]))
     px=bar[3];worst=min(worst,net(px))
     if not can:paper=max(net(px),paper if paper is not None else -10**10)
     if not can and j==at and bar[2]<p.L<=px:ambiguous=True
     if not pending:
      hardpx=bar[2] if v.get('use_low') and (can or j>at) else px
      state(i,j,hardpx,bar[1] if can or j>at else px,'bar')
     if pending:continue
     if watch and not checked and mode=='repair' and j>=v.get('recheck',2):
      checked=True;op['review']=px;state(i,j,px,px,'repair');op['recovered']=not pending
     if can and not watch and v.get('warning') and not warn:
      if breach is None and px<p.F-eps:breach=j
      if breach is not None and j>=breach+3:
       warn=True;state(i,j,px,px,'intraday')
     if pending and not can:break
  cl=m.c[k];mark=tick(cl);cur=net(cl);worst=min(worst,cur)
  if not can:buy_close=mark
  F=p.F;new=high is None or cl>high+eps
  if new:p.stale=0
  else:p.stale+=1
  if not fixed:
   y=state(i,47,cl,cl,'close')
   if not pending:
    if v.get('protect')!='fixed':
     step=retraced if new and can_raise and retraced is not None and v.get('protect')=='trail' else 0
     p.F=protect(p.F,p.H,p.U,cl,step)
    if new:
     high=cl;can_raise=cur>0;retraced=None
    elif cl<high-eps:
     retraced=min(retraced if retraced is not None else np.inf,m.l[k])
    elif retraced is not None:retraced=min(retraced,m.l[k])
   if detail:
    rr={}
    if can:
     key=(s,a['W'],i)
     if not hasattr(m,'holdres'):m.holdres={}
     if key not in m.holdres:m.holdres[key]=relative(m,*key,False)
     rr=m.holdres[key]
    rel=min(rr.get('res_pc',np.nan),rr.get('res_o',np.nan))
    label='lost' if not y['held'] else 'stale' if not y['progress'] else ('unknown' if not isfinite(rel) else 'active' if rel>0 else 'follower')
    prior=m.valid[s];past=prior[prior<i][-5:]
    closes.append(dict(i=i,F=F,nextF=p.F,close=cl,net=cur,locked=pending,label=label,age=p.days,stale=p.stale,amt=m.amt[k],flow=m.v[k]/m.v[s,past].mean() if len(past)==5 else np.nan,**rr,**y))
   p.best=max(p.best,cl)
  path.append((i,proceeds,div,q,mark,pending))
 return result()
def ratio_int(v,n):return (2*v+n)//(2*n)
