"""Separate cent-based ledger and sampled chronological walk, independent of engine.py."""
from pathlib import Path
import sys,math,json,hashlib
import pandas as pd,numpy as np
from decimal import Decimal,ROUND_HALF_UP
def money(v):return Decimal(str(v)).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)
def quote(px,q,date,sell):
 v=Decimal(str(px))*int(q)
 lines=[money(max(Decimal(5),v*Decimal('0.00025'))),money(v*Decimal('0.00002' if date<'2022-04-29' else '0.00001')),money(v*Decimal('0.001' if date<'2023-08-28' else '0.0005')) if sell else money(0),money(v*Decimal('0.0005'))]
 return money(v+(-1 if sell else 1)*sum(lines)),lines
def audit(out):
 days=pd.read_csv('data/index.csv.gz').date.tolist()
 fills=pd.read_csv(out/'fills.csv');equity=pd.read_csv(out/'equity.csv')
 o=pd.read_csv(out/'orders.csv');e=pd.read_parquet('data/features.parquet').set_index('id')
 ex=pd.read_parquet('data/bonus.parquet');ex={(a.code,a.date):(a.cash,a.stock) for a in ex.itertuples()}
 x=pd.read_parquet('data/market.parquet',filters=[('code','in',list(fills.code.unique()))])
 x=x[x.tradestatus==1].set_index(['code','i'])
 checked=[];counts=[]
 for seg in ['train','select','check','whole']:
  if seg not in set(equity.segment):continue
  f=fills[(fills.strategy=='base')&(fills.segment==seg)]
  eq=equity[(equity.strategy=='base')&(equity.segment==seg)].set_index('date')
  cap=money(10000);v={};seen=set()
  for r in f.itertuples():
   code=r.code;z=e.loc[r.id];buy=int(r.buy);sell=int(r.sell);assert buy==z['T']+1
   d=x.loc[(code,buy)]
   assert d.open==r.price and r.price<r.P and r.P<=30 and r.q%100==0
   assert z.C>z.H and z.mv>=199.9999999 and z.notice<days[z['T']] and z.effective<=days[z['T']]
   assert abs(r.P-min(30,math.floor(d.preclose*101+1e-6)/100,math.floor(d.preclose*110+.500001)/100-.01))<1e-6
   paid,bfees=quote(r.price,r.q,days[buy],False)
   assert abs(paid-money(r.paid))<Decimal('.01') and cap>=paid
   begin=cap;cap-=paid;q=int(r.q);div=money(0);prev=r.price
   spend,fees=quote(r.P,q,days[buy],False);stress,_=quote(r.S,q,days[buy],True)
   assert spend<=begin and spend-stress<=money(begin/100)
   more,_=quote(r.P,q+100,days[buy],False);test,_=quote(r.S,q+100,days[buy],True)
   assert more>begin or more-test>money(begin/100)
   for i in range(buy,(sell if sell>=0 else days.index(eq.index[-1]))+1):
    assert i not in seen;seen.add(i)
    day=days[i]
    if i>buy and (code,day) in ex:
     cash,s=ex[code,day];div+=money(cash*q*.8);q=math.floor(q*(1+s)+.5)
    px=prev
    if (code,i) in x.index:px=x.loc[(code,i),'close']
    prev=px
    if i==sell:
     assert sell>buy and x.loc[(code,sell),'open']==r.sell_px
     rec,sfees=quote(r.sell_px,q,day,True)
     cap+=rec+div;assert cap-begin==money(r.pnl)
     checked.append(dict(segment=seg,id=r.id,initial=begin,T=days[int(r.T)],H=r.H,P=r.P,entry=days[buy],price=r.price,q=r.q,buy_cost='+'.join(map(str,bfees)),paid=paid,lock=days[int(r.trigger)],exit=day,sell_px=r.sell_px,sell_q=q,sell_cost='+'.join(map(str,sfees)),received=rec,div=div,net=cap-begin,end=cap))
     v[day]=cap
    else:v[day]=cap+money(px*q)+div
    assert money(eq.loc[day,'cash'])==cap
   if sell==-1:assert r.openpos
  val=pd.Series(v).reindex(eq.index).ffill().fillna(money(10000))
  assert np.max(abs(val.astype(float)-eq.equity))<.001
  counts.append(dict(segment=seg,days=len(eq),trades=len(f),max_difference=round(np.max(abs(val.astype(float)-eq.equity)),5)))
 pd.DataFrame(counts).to_csv(out/'audit.csv',index=False)
 a=pd.DataFrame(checked)
 a.to_csv(out/'ledger.csv',index=False)
 s=a[a.segment=='whole'];t=[]
 for k,g in [('win',s[s.net>0]),('loss',s[s.net<0])]:
  if len(g):t.append(dict(category=k,**g.sample(1,random_state=714).iloc[0].to_dict()))
 for label in ['cannot_lot','above_limit','equal?']:
  g=o[o.status==label]
  if len(g):
   r=g.sample(1,random_state=23).iloc[0];z=e.loc[r.id]
   p=pd.read_parquet('data/market.parquet',filters=[('code','=',r.code),('i','=',int(r.buy))]).iloc[0]
   pay,cost=quote(r.P,100,days[int(r.buy)],False);receipt,_=quote(r.S,100,days[int(r.buy)],True)
   assert (pay-receipt>money(100) or pay>money(10000)) if label=='cannot_lot' else p.open>=r.P-.000001
   t.append(dict(category=label,id=r.id,H=r.H,T=days[int(r['T'])],entry=days[int(r.buy)],P=r.P,observed_open=p.open,risk_one_lot=pay-receipt))
 pd.DataFrame(t).to_csv(out/'manual.csv',index=False)
if __name__=='__main__':audit(Path(sys.argv[1]))
