"""Integer fen for prices, principal, risk and all postings."""
from dataclasses import dataclass
from math import isfinite,floor
def tick(x):return int(floor(x*100+.5000001))
def down(x):return int(floor(x*100+.0000001))
def ratio(a,b):return (int(a)*2+b)//(2*b)
def fees(v,date,sell,bp):
 return max(500,ratio(v,4000)),ratio(v,50000 if date<'2022-04-29' else 100000),ratio(v,1000 if date<'2023-08-28' else 2000) if sell else 0,ratio(v*bp,10000)
def buy(p,q,date,bp):return p*q+sum(fees(p*q,date,False,bp))
def sell(p,q,date,bp):return p*q-sum(fees(p*q,date,True,bp))
@dataclass(frozen=True)
class Limits:
 floor:int
 ceiling:int
 stress:int
 target:int
 minimum:float|None
def size(p,bounds,cash,risk,date,bp,lot):
 lo,hi,S,J,r=bounds.floor,bounds.ceiling,bounds.stress,bounds.target,bounds.minimum
 if not (max(0,lo,S)<p<=hi and (r is None or J>p)):return 0
 if S<=0:return 0
 n=min(cash//p,risk//(p-S))//lot*lot
 while n>0:
  spend=buy(p,n,date,bp)
  loss=spend-sell(S,n,date,bp)
  if spend<=cash and 0<loss<=risk:
   if r is None:return n
   g=sell(J,n,date,bp)-spend
   if g>0 and g>=loss*r:return n
  n-=lot
 return 0
def highest(bounds,cash,risk,date,bp,lot):
 # For every fixed lot G declines and loss increases with price.
 a=max(0,bounds.floor,bounds.stress);b=bounds.ceiling+1;res=0
 while b-a>1:
  mid=(a+b)//2
  if size(mid,bounds,cash,risk,date,bp,lot):res=mid;a=mid
  else:b=mid
 return res
@dataclass
class Wallet:
 cash:int
 frozen:int=0
 shares:int=0
 cost:int=0
 acquired:int=-1
 owner:str=''
 symbol:str=''
 receivable:int=0
 def equity(self,px):return self.cash+self.shares*px+self.receivable
 def reserve(self,amount,symbol,owner):
  if self.shares or self.frozen:return 'duplicate' if symbol==self.symbol else 'occupied'
  if amount>self.cash:return 'cash'
  self.frozen=amount;self.symbol=symbol;self.owner=owner
  return ''
 def release(self,confirmed=True):
  if confirmed:self.frozen=0
 def fill(self,day,q,cost,ack=True):
  assert self.frozen>=cost and self.cash>=cost
  self.cash-=cost;self.frozen-=cost;self.cost+=cost;self.shares+=q;self.acquired=day
  self.release(ack)
 def can_sell(self,i):return self.shares if self.acquired<i else 0
 def dispose(self,i,q,received):
  assert 0<q<=self.can_sell(i)
  self.shares-=q;self.cash+=received
  if not self.shares:self.cost=0
