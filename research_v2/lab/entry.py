from core.replay import *
from core.data import np,good
from strategies.rebound_reaccel import scale,eps
def budget(cash,risk):return int(cash*risk+.5)
def plan(m,agent,z,equity):
 v=agent.v;p=m.p;s=z.s;i=z.D;d=m.d[i];bp=v['bp'];risk=budget(equity,v['risk']);lot=p['lot_shares']
 early=z.arm!='H';stage=v['stage']
 low,up=limits(z.pc,0,d)
 b=agent.bounds(z,early,up-1)
 model=v.get('model','res')
 a=dict(id=z.id,code=z.code,s=s,W=z.W,D=i,day=i+int(stage!='D'),reason='',q=0,planned=0,budget=risk,decision=47,bp=bp,prior=z.prevamt)
 def end(reason):return dict(a,reason=reason)
 def set_limit(price,bd,capital,cap,date,ceiling):
  q=size(price,bd,capital,cap,date,bp,lot) if price<=ceiling else 0
  if not q:return 'no_lot' if bd.target>=0 or bd.minimum is None else 'no_U'
  spend=buy(price,q,date,bp);loss=spend-sell(bd.stress,q,date,bp)
  a.update(P=price,planned=q,S=bd.stress,J=bd.target,reserve=spend,loss=loss,G=sell(bd.target,q,date,bp)-spend if bd.target>0 else np.nan)
  return ''
 if stage=='D':
  # Only immutable pre-session anchors enter the intraday agent.
  base=NS(**{k:getattr(z,k) for k in ['arm','F','H','U','L','pc','A','near']})
  a['decision']=-3
  bars=m.bars.get((s,i))
  if bars is None:return end('minutes?')
  if not np.isfinite(z.shares):return end('shares?')
  if not isfinite(z.U) and not early and b.minimum is not None:return end('no_U')
  why='no_cross';h=-1;l=1e12;val=vol=0
  for j,bar in enumerate(bars[:46]):
   if not np.isfinite(bar).all() or bar[2]<=0 or min(bar[4:])<0:return end('minutes?')
   h=max(h,bar[1]);l=min(l,bar[2]);val+=bar[5];vol+=bar[4]
   if j==0:continue
   px=bar[3];a['decision']=j
   if (early and (h>=z.H-eps or l<z.L-eps)) or (not early and h>=z.U-eps):return end('forbidden')
   if bar[4]<=0 or px<=z.F+eps:continue
   if val<p['min_signal_amount_cny']:why='volume';continue
   if px*z.shares<p['min_total_cap_cny'] or tick(px)>=up or px>p['max_price_cny']:why='price_or_cap';continue
   x=AsOf((i,j),dict(O=bars[0,0],hi=h,lo=l,px=px,close=False,residuals=(np.nan,np.nan)))
   why=agent.qualify(base,x)
   if why:continue
   why=set_limit(tick(px),b,equity,risk,d,b.ceiling)
   if why:continue
   obs=[m.bars[s,t][:j+1,4].sum() for t in range(i-5,i) if (s,t) in m.bars]
   a.update(amount=val,volume=vol,flow=vol/np.mean(obs) if len(obs)==5 and min(obs)>0 else np.nan,pmax=highest(b,equity,risk,d,bp,lot),F=z.F,L=z.L,H=z.H,U=z.U,A=z.A)
   return a
  return end(why or 'wait')
 res=tuple(getattr(z,model+'_'+k,np.nan) for k in ['pc','o'])
 x=AsOf((i,47),dict(O=z.O,hi=z.high,lo=z.low,px=z.C,close=True,residuals=res))
 why=agent.qualify(z,x)
 if why and why!='model?':return end(why)
 if why:a['missing_model']=True
 if tick(z.C)>=up:return end('limit_up')
 if v.get('flow_filter') and not z.flow>=v['flow_filter']:return end('flow' if isfinite(z.flow) else 'flow?')
 if z.gate and z.gate!='amount?':return end(z.gate)
 if v.get('prev'):
  if not np.isfinite(z.prevamt):return end('amount?')
  if z.prevamt<p['min_signal_amount_cny']:return end('prev_amount')
 elif z.amount<p['min_signal_amount_cny']:return end('amount')
 P=tick(z.C);qty=size(P,b,equity,risk,d,bp,lot)
 if not qty:
  if b.target<0 and b.minimum is not None:return end('no_U')
  return end('D_lot' if not size(P,Limits(b.floor,b.ceiling,b.stress,b.target,None),equity,risk,d,bp,lot) else 'space')
 if why:return end(why)
 ceiling=highest(b,equity,risk,d,bp,lot)
 assert ceiling>=P
 a.update(Dmax=ceiling,Dqty=qty,prior=z.amount)
 if z.gate=='amount?' and not v.get('prev'):return end('amount?')
 return a
def recheck(m,agent,z,a,cash):
 p=m.p;v=agent.v;i=a['day'];s=z.s;d=m.d[i];early=z.arm!='H'
 a=a.copy();a['decision']=-2 if v['stage']=='daily' else 1
 def end(why):return dict(a,reason=why)
 if m.trade[s,i]==0:return end('halt')
 if not np.isfinite(m.st[s,i]) or not m.pc[s,i]>0:return end('quote?')
 if m.st[s,i]:return end('ST')
 pc=m.pc[s,i];f=pc/z.C
 lo,up=limits(pc,0,d);base=scale(z,f)
 bd=agent.bounds(base,early,up-1)
 risk=min(a['budget'],budget(cash,v['risk']));lot=p['lot_shares'];bp=v['bp']
 maxp=min(int(a['Dmax']*f+eps),highest(bd,cash,risk,d,bp,lot))
 a.update(budget=risk,pmax=maxp,F=base.F,L=base.L,H=base.H,U=base.U,A=base.A)
 if maxp<=bd.floor:return end('no_lot')
 cap=m.cap(s,i)[0]
 if not np.isfinite(cap):return end('shares?')
 auction=v['stage']=='daily'
 if auction:
  P=min(down(pc*1.01),maxp,up-1,down(p['max_price_cny']))
  px=P/100;h=l=px
 else:
  x=prefix(m,s,i,1)
  if x is None:return end('minutes?')
  px=x.get('px');P=tick(px);l=x.get('lo');h=x.get('hi')
  if P>=up:return end('limit_up')
 a.update(check=px,high=h,low=l)
 if px*cap<p['min_total_cap_cny']:return end('size')
 why=agent.entry(base,AsOf((i,a['decision']),dict(px=px,early=early,auction=auction,hi=h,lo=l,ceiling=maxp)),NS(cash=cash))
 if why:return end(why)
 q=size(P,bd,cash,risk,d,bp,lot)
 if not q:return end('no_lot')
 spent=buy(P,q,d,bp)
 return dict(a,P=P,planned=q,S=bd.stress,J=bd.target,reserve=spent,loss=spent-sell(bd.stress,q,d,bp),G=sell(bd.target,q,d,bp)-spent if bd.target>0 else np.nan)
def execute(m,agent,a,cash):
 v=agent.v;i=a['day'];j=a['decision']
 b=Broker(cash,m.p['lot_shares'],v['bp'],v['cap'])
 it=Intent(m.p['strategy'],a['code'],(i,j),a['prior'],a['P'],a['planned'],{})
 ans=confirm(m,a['s'],b,it,i,v)
 return agent.on_execution(ans,a.copy())
