from core.replay import *
from core.portfolio import *
from .shape import local,eps
def alarm(o,F,pc,gap=-.02):
 return o<F-eps or o<=pc*(1+gap)+eps
def repair(p,F,pc,gap=-.02):
 return p>=F-eps and p>pc*(1+gap)+eps
def structure(early,p,hi,lo,z):
 if early:
  if hi>=z.H-eps:return 'touch_H'
  if lo<z.L-eps:return 'break_L'
 elif hi>=z.U-eps:return 'touch_U'
 if p<=z.F+eps:return 'lost_line'
 return ''
def scale(z,f):
 return NS(**{k:getattr(z,k)*f for k in ['F','H','L','U','A','near']})
def protect(F,H,U,c,extra=0):
 return max(F,H if c>H+eps else F,U if c>U+eps else F,extra)
@register('rebound_reaccel')
class Rebound:
 version='1.0'
 requires=('daily','5min','industry','shares','equity','index')
 warmup=60
 branches=('E','D','daily')
 def __init__(self,cfg,v):self.p=cfg;self.v=v
 def discover(self,asof,state):
  from .shape import scan
  return scan(**asof.get('history'),cut=asof.at[0])
 def qualify(self,z,asof):
  mode=self.v.get('model','res')
  p=asof.get('px')
  why=structure(z.arm!='H',p,asof.get('hi'),asof.get('lo'),z)
  if why:return why
  if asof.get('close') and p<z.Rlo-eps:return 'lost_R'
  if mode=='line':return ''
  if p<=max(asof.get('O'),z.pc)+eps:
   if mode=='highflat' and p==asof.get('O')>z.pc and asof.get('lo')>z.pc:return ''
   return 'not_double'
  if mode in ('double','highflat'):return ''
  x,y=asof.get('residuals')
  if not (isfinite(x) and isfinite(y)):return 'model?'
  if min(x,y)<=0:return 'relative'
  return ''
 def bounds(self,z,early,top):
  v=self.v
  S=down((z.L if early else z.H)-z.A*v.get('stress',1))
  J=(z.near if v.get('local') else z.H) if early else z.U
  r=v.get('ratio',self.p['min_plan_ratio'])
  return Limits(down(z.F),min(top,down(self.p['max_price_cny'])),S,down(J) if isfinite(J) else -1,r)
 def entry(self,z,asof,portfolio):
  px=asof.get('px')
  why=structure(asof.get('early'),px,asof.get('hi'),asof.get('lo'),z) if not asof.get('auction') else ''
  if why:return why
  if tick(px)>asof.get('ceiling'):return 'expensive'
  return ''
 def assess(self,p,x):
  return dict(held=x.get('px')>=p.F-eps,progress=x.get('px')>p.best+eps)
 def exit(self,p,state,x):
  px=x.get('px');v=self.v;gap=self.p['opening_gap_alarm']
  hard=v.get('hard','both');stage=x.get('stage')
  reasons=[]
  if stage=='close' or hard!='close':
   if hard!='money' and px<p.L-eps:reasons.append('L')
   if hard!='L' and x.get('net')<=-p.risk:reasons.append('money')
  if stage=='alarm':reasons.append('alarm')
  if stage=='repair' and not repair(px,p.F,p.pc,gap):reasons.append('repair')
  if stage=='intraday' and not state['held']:reasons.append('15min')
  if stage=='close':
   if not state['held']:reasons.append('line')
   if p.days>=v.get('maxdays',self.p['max_holding_market_days']):reasons.append('expiry')
   if p.stale>=v.get('stale',10**6):reasons.append('stale')
  if v.get('protect')=='target' and x.get('hi')>=p.J-eps:reasons.append('target')
  return reasons
 def on_execution(self,report,state):
  state.update(report)
  return state
