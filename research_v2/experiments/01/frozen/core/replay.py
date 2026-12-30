"""A completed tick is the sole interface to the strategy. Source adapters own future buffers."""
from dataclasses import dataclass,field
from types import SimpleNamespace as NS, MappingProxyType
from .execution import *
from .data import endtime,good
registry={}
def register(key):
 def put(cls):
  assert all(callable(getattr(cls,k,None)) for k in ('discover','qualify','entry','assess','exit','on_execution'))
  registry[key]=cls
  return cls
 return put
@dataclass(frozen=True)
class AsOf:
 at:tuple
 fields:dict
 available:dict=field(default_factory=dict)
 def get(self,name,at=None):
  at=at or self.at
  if at>self.at or self.available.get(name,self.at)>at:raise ValueError('unavailable')
  return self.fields[name]
 def __post_init__(self):
  object.__setattr__(self,'fields',MappingProxyType({k:v for k,v in self.fields.items() if self.available.get(k,self.at)<=self.at}))
@dataclass
class Intent:
 strategy_id:str
 code:str
 at:tuple
 prev:float
 price:int
 q:int
 evidence:dict
class Broker:
 def __init__(self,cash,lot,bp,cap):
  self.wallet=Wallet(cash);self.lot=lot;self.bp=bp;self.cap=cap;self.pending=None;self.log=[]
 def submit(self,it,date):
  if it.at[1]>45:return 'late'
  if it.price<=0 or it.q<=0 or it.q%self.lot:return 'invalid'
  amount=buy(it.price,it.q,date,self.bp)
  reason=self.wallet.reserve(amount,it.code,it.strategy_id)
  self.log.append((it.at,it.code,it.strategy_id,it.price,it.q,reason or 'order',self.wallet.frozen))
  if not reason:self.pending=it
  return reason
 def settle(self,bar,date,now,scenario='strict',auction=False,ack=True):
  it=self.pending
  assert it and it.at<now and now[1]<47
  q,px,why=cross(it.price,it.q,bar,self.cap,self.lot,scenario,auction)
  cost=buy(px,q,date,self.bp) if q else 0
  self.wallet.fill(now[0],q,cost,ack) if q else self.wallet.release(ack)
  self.log.append((now,it.code,it.strategy_id,px,q,why,self.wallet.frozen))
  if ack:self.pending=None
  return dict(q=q,price=px,paid=cost,reason=why,confirmed=now[1],cancelled=it.q-q if ack else 0)
 def sell(self,day,q,price,date):
  if self.wallet.can_sell(day)<q:return 'T+1'
  self.wallet.dispose(day,q,sell(price,q,date,self.bp))
  return 'sold'
def stream(events,agents,broker,state):
 """Single cash sleeve shared by agents. Call repeatedly on successive chunks."""
 for x in events:
  i,j=x.at;day=x.get('date')
  if broker.pending and x.at>broker.pending.at:
   owner=broker.pending.strategy_id
   rpt=broker.settle(x.get('bar'),day,x.at)
   agents[owner].on_execution(rpt,state)
  w=broker.wallet
  if w.shares:
   agent=agents[w.owner];v=agent.assess(w,x)
   if agent.exit(w,v,x):
    status=broker.sell(i,w.shares,x.get('bid'),day)
    state.setdefault('actions',[]).append((x.at,status))
  intents=[]
  for name,agent in agents.items():
   for ob in agent.discover(x,state):
    if agent.qualify(ob,x):
     it=agent.entry(ob,x,w)
     if it:intents.append(it)
  for it in sorted(intents,key=priority):broker.submit(it,day)
  state.setdefault('nav',[]).append((x.at,w.equity(x.get('bid'))))
 return state
def prefix(m,s,i,j):
 b=m.bars.get((s,i))
 if b is None or not good(b[:j+1]) or b[j,4]<=0:return None
 return AsOf((i,j),dict(O=b[0,0],hi=b[:j+1,1].max(),lo=b[:j+1,2].min(),px=b[j,3],amount=b[:j+1,5].sum(),volume=b[:j+1,4].sum()))
def confirm(m,s,broker,it,buy_day,variant):
 """Only reached after size, funds and time priority have been resolved."""
 d=m.d[buy_day];err=broker.submit(it,d)
 if err:return dict(reason=err,q=0)
 j=it.at[1];auction=j==-2;k=-1 if auction else j+1+variant.get('delay',0)
 if k>=47:broker.wallet.release();return dict(q=0,reason='late',confirmed=46)
 if auction:bar=[m.o[s,buy_day]]
 else:
  b=m.bars.get((s,buy_day))
  if b is None or not good(b[k:k+1]):return dict(q=0,reason='report?',confirmed=k)
  bar=b[k]
 return broker.settle(bar,d,(buy_day,k),variant.get('scenario','strict'),auction)
