import unittest,numpy as np
from strategies.rebound_reaccel import *
from lab.holding import holding
from lab.entry import execute
import json
from pathlib import Path
class Rules(unittest.TestCase):
 def test_levels(self):
  h=[11.4,10.2,10.3,10.1];l=[10,10.1,10.2,10]
  self.assertEqual(local(h[:3],l[:3],0,11.4)[1],-1)
  self.assertEqual(local(h,l,0,11.4)[1],2)
  self.assertEqual(local(h+[10.4],l+[10],0,11.4)[0],4)
  self.assertTrue(local(h+[10.4],l+[10],0,11.4)[4])
  z=NS(F=10.30,H=11.4,L=10,U=np.nan)
  self.assertFalse(structure(True,10.4,10.4,10.05,z))
  self.assertTrue(all(structure(True,*x,z) for x in [(10.4,11.4,10.2),(10.4,10.9,9.99),(10.3,10.4,10.1)]))
  self.assertTrue(alarm(10.18,10.30,10.6));self.assertTrue(repair(10.42,10.30,10.6));self.assertFalse(repair(10.32,10.30,10.6))
  self.assertEqual(round((10.18-10.6)*100),-42)
  self.assertEqual(protect(10.3,11.4,12,11.02,10.66),10.66)
  self.assertEqual(protect(10.3,11.4,12,11.40),10.3)
 def setUp(self):
  cfg=json.loads(Path('experiments/01/plan.json').read_text('utf8'))
  m=NS(p=cfg,peers=lambda *args:("","",[]),d=['2024-01-'+str(i+1).zfill(2) for i in range(15)],bonus={},bars={},valid=[np.arange(15)],n=15)
  for k,x in dict(ok=True,trade=1,st=0,pc=10.40,v=100000,amt=1e6,f=1,o=10.40,c=10.40,l=10.30).items():setattr(m,k,np.full((1,15),x))
  for j in range(15):m.bars[0,j]=np.tile([10.4,10.4,10.4,10.4,100000,1040000],(48,1))
  self.m=m;self.r=dict(s=0,day=0,price=1040,q=100,paid=104700,confirmed=2,F=10.30,L=10,H=11.4,U=12,J=1140,budget=10000,W=0)
 def run_case(self,**opt):return holding(self.m,Rebound(self.m.p,dict(dict(stage='E',bp=5,cap=.01),**opt)),self.r,14,True)
 def test_t1(self):
  self.m.bars[0,0][4,3]=9.98;self.m.c[0,0]=10.1;self.m.o[0,1]=10.9
  a=self.run_case()
  self.assertEqual((a['trigger'],a['exit_day'],a['exit_j'],a['why']),(0,1,-1,'L'))
  self.m.c[0,4]=12;self.assertEqual(self.run_case()['pnl'],a['pnl'])
 def test_expiry(self):
  self.m.ok[0,9]=False;self.m.trade[0,9]=0
  a=self.run_case()
  self.assertEqual((a['trigger'],a['exit_day']),(9,10))
  self.m.ok[0,10:]=False
  self.assertEqual(self.run_case()['exit_day'],-1)
 def test_corporate(self):
  self.m.bonus[0,1]=(.1,.1,'2024-01-02','2023-12-20')
  a=self.run_case(fixed=1)
  self.assertEqual(a['div'],800);self.assertEqual(a['_sales'][0][3],110)
  self.assertEqual(a['pnl'],a['day1']+a['gap']+a['later']+800-a['fees'])
 def test_delay(self):
  a=dict(s=0,code='x',day=0,decision=1,prior=2,P=1050,planned=100)
  self.m.bars[0,0][3,0]=10.6
  v=dict(stage='E',bp=5,cap=.01)
  self.assertEqual(execute(self.m,Rebound(self.m.p,v),a,1000000)['q'],100)
  self.assertEqual(execute(self.m,Rebound(self.m.p,dict(v,delay=1)),a,1000000)['q'],0)
