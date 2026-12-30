"""Independent ledger in Decimal yuan, reconstructed from orders and sale reports."""
from decimal import Decimal as D,ROUND_HALF_UP
from pathlib import Path
import pandas as pd,numpy as np,collections,math,json
def fee(px,q,date,bp,side):
 gross=D(int(px))*int(q)/100
 rates=[max(D('5'),gross*D('.00025')),gross*(D('.00002') if date<'2022-04-29' else D('.00001')),
        gross*(D('.001') if date<'2023-08-28' else D('.0005')) if side else D(0),gross*D(int(bp))/10000]
 return [int(x.quantize(D('.01'),rounding=ROUND_HALF_UP)*100) for x in rates]
def verify(m,vs):
 folder=m.out
 def read(k):return pd.read_parquet(folder/(k+'.parquet'))
 sales=collections.defaultdict(list);rights=collections.defaultdict(list)
 for name,dct in [('sales',sales),('rights',rights)]:
  if not (folder/(name+'.parquet')).exists():continue
  for r in read(name).itertuples():dct[r.variant,r.segment,r.id].append(r)
 fills=read('fills');nav=read('nav');ind=read('ind');summary=read('summary')
 daily=collections.defaultdict(list);trades=[]
 for x in [ind[ind.q>0].assign(segment='ind'),fills]:
  for r in x.itertuples():
   key=(r.variant,r.segment,r.id);s=m.ids[r.code];i=int(r.day);u=vs[r.variant];bp=u['bp'];q=int(r.q);j=int(r.confirmed)
   d=m.d[i];price=int(r.price);amount=q*price
   assert 0<q<=r.planned and r.planned%100==0 and price<=r.P and price<3001,key
   if j>=0:
    bar=m.bars[s,i][j];opening=int(round(bar[0]*100))
    assert j==r.decision+1+u.get('delay',0) and j<=46 and bar[4]*u['cap']>=q
    if u.get('scenario')=='touch':assert price==min(opening,r.P) and bar[2]*100<=r.P+.01
    else:assert price==opening and (price<r.P or u.get('scenario')=='equal')
   else:assert price==round(m.o[s,i]*100) and price<r.P
   charges=fee(price,q,d,bp,False);paid=amount+sum(charges)
   assert r.paid==paid and paid<=r.reserve,key
   daily[key[:2]].append((i,j,'buy',r.id,-paid,q,s))
   rec=0;qty=q;inc=0;total=0
   for z in rights[key]:
    cash,stock,pay,n=m.bonus[s,z.i]
    base=qty-sum(a.q for a in sales[key] if a.i<z.i)
    gross=int((D(str(cash))*int(base)*100).quantize(D('1'),rounding=ROUND_HALF_UP))
    tax=int((D(gross)/5).quantize(D('1'),rounding=ROUND_HALF_UP))
    assert gross==z.gross and tax==z.tax and z.add==int(base*stock+.5)
    qty+=z.add;inc+=gross-tax
    daily[key[:2]].append((z.i,-3,'paid' if pay and pay<=m.d[z.i] else 'rights',r.id,gross-tax,z.add,s))
   for z in sales[key]:
    assert z.i>i and z.q<=qty and z.price>z.lower and z.i>=r.trigger,key
    if z.j==-1:assert z.price==round(m.o[s,z.i]*100) and z.i>r.trigger
    else:
     bar=m.bars[s,z.i][z.j]
     assert z.price==round(bar[0]*100) and z.q<=bar[4]*u['cap']+.001
     if z.i==r.trigger:assert z.j>r.trigger_j
    val=z.price*z.q;net=val-sum(fee(z.price,z.q,m.d[z.i],bp,True))
    assert net==z.net
    qty-=z.q;rec+=net;total+=val
    daily[key[:2]].append((z.i,z.j,'sell',r.id,net,-z.q,s))
   assert qty==r.qty_end and r.div==inc and r.fees==paid-amount+total-rec,key
   if not qty:assert rec+inc-paid==r.pnl==r.day1+r.gap+r.later+r.div-r.fees,key
   trades.append([*key,price,q,*charges,paid,rec,inc,qty,rec+inc-paid if not qty else np.nan])
 pd.DataFrame(trades,columns='variant segment id px q commission transfer stamp friction paid net_sales dividend q_end realized'.split()).to_parquet(folder/'audit_trades.parquet',index=False)
 checked=[];rows=0
 for key,x in nav.groupby(['variant','segment'],sort=False):
  events=collections.defaultdict(list)
  for e in sorted(daily[key],key=lambda e:(e[0],e[1],e[2]=='buy')):events[e[0]].append(e)
  cash=vs[key[0]]['cash']*100;due=qty=px=0;high=cash;dd=0
  for z in x.itertuples():
   for i,j,side,oid,value,shares,s in events[z.i]:
    if side=='buy':assert qty==0,(key,i,oid)
    if side=='rights':due+=value
    else:cash+=value
    qty+=shares;assert qty>=0 and cash>=0
   if qty and m.ok[s,z.i]:px=round(m.c[s,z.i]*100)
   if not qty:px=0
   nav0=cash+due+qty*px;high=max(high,nav0);dd=max(dd,1-nav0/high)
   assert (cash,due,qty,px,nav0)==(z.cash,z.due,z.q,z.px,z.nav),(key,z.i,cash,due,qty,px,nav0,z)
   rows+=1
  expected=summary[(summary.variant==key[0])&(summary.segment==key[1])].iloc[0]
  assert expected.nav==nav0 and abs(dd-expected.dd)<1e-10
  checked.append([*key,len(x),nav0,dd,0])
 pd.DataFrame(checked,columns='variant segment days ending dd error_fen'.split()).to_csv(folder/'audit.csv',index=False)
 return dict(accounts=len(checked),trades=len(trades),days=rows,difference_fen=0)
