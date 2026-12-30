from .portfolio import *
def limits(pc,st,d):
 scale=5 if st==1 and d<'2026-07-06' else 10
 return tick(pc*(1-scale/100)),tick(pc*(1+scale/100))
def band(ref,d,side):
 if d<'2023-04-10':return 0 if side=='sell' else 10**9
 width=max(10,ratio(2*ref,100))
 return ref-width if side=='sell' else ref+width
def available(q,vol,cap,lot=100):
 return min(q,int(vol*cap)//lot*lot)
def cross(limit,q,bar,cap,lot,scenario='strict',auction=False):
 px=tick(bar[0])
 if px>limit:
  if not auction and tick(bar[2])<=limit:
   if scenario=='touch':px=limit
   else:return 0,0,'touch'
  else:return 0,0,'above'
 if px==limit and scenario not in ('equal','touch'):return 0,0,'equal'
 fill=q if auction else available(q,bar[4],cap,lot)
 if scenario=='partial' and fill>=lot*2:fill=fill//(2*lot)*lot
 return fill,px,'filled' if fill else 'thin'
def sellable(q,bar,cap,lower,ref,date,auction=False):
 price=tick(bar[0])
 if price<=lower or (not auction and price<band(ref,date,'sell')):return 0
 return q if auction else available(q,bar[4],cap,1)
def priority(a):
 return a.at,-a.prev if isfinite(a.prev) else float('inf'),a.code,a.strategy_id
