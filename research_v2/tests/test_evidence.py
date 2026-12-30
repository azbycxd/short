"""Additional contract tests and actual-data prefix tests."""
import unittest,json
from pathlib import Path
import pandas as pd,numpy as np
from core.replay import *
from strategies.rebound_reaccel import Rebound
from lab.entry import recheck,execute
from lab.holding import holding
class Evidence(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.root=Path('experiments/01')
  cls.p=json.loads((cls.root/'plan.json').read_text('utf8'))
  cls.vs=json.loads((cls.root/'variants.json').read_text('utf8'))
 def test_real_0940(self):
  folder=self.root/'main'
  if not (folder/'orders.parquet').exists():self.skipTest('run full ledger first')
  orders=pd.read_parquet(folder/'orders.parquet')
  x=pd.read_parquet(folder/'signals.parquet')
  cal=pd.read_csv(folder/'calendar.csv').date.to_numpy()
  agent=Rebound(self.p,self.vs['M_E'])
  for a in orders[(orders.variant=='M_E')&(orders.segment=='review')].itertuples():
   z=x[(x.arm=='M')&(x.id==a.id)].iloc[0]
   s=0;i=a.day
   data=pd.read_parquet('cache/min1/'+a.code+'.parquet')
   day=cal[i]
   rows=data[data.timestamp.between(day,day+' 09:45:00')].iloc[:,3:].values.astype(float)
   def agg(r):return [r[0,0],r[:,1].max(),r[:,2].min(),r[-1,3],r[:,4].sum(),r[:,5].sum()]
   bars=np.round(np.array([agg(rows[:6]),agg(rows[6:11]),agg(rows[11:16])]),2)
   v=pd.read_parquet('../data/market.parquet',filters=[('code','=',a.code),('i','=',i)]).iloc[0]
   z=z.copy();z.s=0
   m=NS(p=self.p,d=cal,st={(s,i):0},trade={(s,i):1},pc={(s,i):v.preclose},bars={(s,i):bars},cap=lambda s,i:(z.shares,'',''))
   info=dict(s=s,code=z.code,prior=z.amount,day=i,Dmax=a.Dmax,budget=a.budget,reason='',planned=0)
   original=recheck(m,agent,z,info,1000000)
   bars[2]=[1,1,1,1,1,1]
   prefix=recheck(m,agent,z,info,1000000)
   self.assertEqual(str(original),str(prefix))
   self.assertEqual(original['planned'],a.planned)
   if a.reason=='equal':
    self.assertEqual(original['P'],a.P)
    self.assertEqual(execute(m,agent,prefix,1000000)['reason'],'thin')
   else:self.assertEqual(original['reason'],a.reason)
 def test_trailing(self):
  m=NS(d=['2024-02-%02d'%(j+1) for j in range(15)],n=15,p=self.p,bonus={},bars={},valid=[np.arange(15)],peers=lambda *args:('','',[]))
  for key,x in dict(ok=True,trade=1,pc=10.40,c=11.02,l=10.85,o=10.95,st=0,amt=1e6,f=1,v=1e5).items():setattr(m,key,np.full((1,15),x))
  m.c[0,:3]=[10.92,10.78,11.02];m.l[0,1]=10.66;m.pc[0,1:]=m.c[0,:-1]
  a=dict(s=0,W=0,price=1040,q=100,day=0,paid=104600,confirmed=2,F=10.3,H=11.4,U=12,L=10,J=1140,budget=10000)
  def path(protect):
   v=dict(self.vs['M_E'],protect=protect,stage='daily')
   return [z['F'] for z in holding(m,Rebound(self.p,v),a,4,True)['_closes']]
  self.assertEqual(path('trail')[:4],[10.3,10.3,10.3,10.66])
  self.assertEqual(path('fixed')[:4],[10.3]*4)
 def test_no_future_accounts(self):
  if not (self.root/'main/nav.parquet').exists():self.skipTest('requires results')
  z=pd.read_parquet(self.root/'main/fills.parquet')
  for label in ['train','select','review']:
   x=z[z.segment==label];dates=pd.read_csv(self.root/'main/calendar.csv').date.to_numpy()
   self.assertTrue((dates[x.W]>=self.p[label][0]).all())
   self.assertTrue((dates[x.day]<=self.p[label][1]).all())
   self.assertTrue((dates[x[x.exit_day>=0].exit_day]<=self.p[label][1]).all())
