import unittest
from core.replay import *
from core.evaluation import tail
class Fiction:
 version='test'
 def __init__(self,key,sym,amount):self.key=key;self.sym=sym;self.amount=amount
 def discover(self,x,state):return [1] if x.at==(0,1) else []
 def qualify(self,o,x):return True
 def entry(self,o,x,w):return Intent(self.key,self.sym,x.at,self.amount,1000,300,{})
 def assess(self,w,x):return True
 def exit(self,w,state,x):return True
 def on_execution(self,r,state):state.update(r)
class Tests(unittest.TestCase):
 def test_stream(self):
  old=registry.copy();registry.clear()
  try:
   register('clock')(Fiction)
   agents={k:registry['clock'](k,s,a) for k,s,a in [('B','z',200),('A','x',500),('C','x',300)]}
   bars=[AsOf(t,dict(date='2024-01-02',bar=[990/100,10,9,10,12000],bid=1100)) for t in [(0,1),(0,2),(0,3),(1,1)]]
   def run(chunks):
    b=Broker(1000000,100,5,.01);st={}
    for g in chunks:stream(g,agents,b,st)
    return b.log,st
   r,x=run([bars]);self.assertEqual((r,x),run([[k] for k in bars]))
   self.assertEqual([a[5] for a in r],['order','duplicate','occupied','filled'])
   self.assertEqual(x['q'],100);self.assertEqual(x['cancelled'],200)
   self.assertEqual([y for _,y in x['actions']],['T+1','T+1','sold'])
   self.assertEqual(x['nav'][-1][1],1000000-buy(990,100,'2024-01-02',5)+sell(1100,100,'2024-01-02',5))
   self.assertGreater(r[0][-1],0);self.assertEqual(r[-1][-1],0);self.assertTrue(tail([x['nav'][-1][1]-1000000])>0)
   self.assertEqual(run([bars[:1]])[0],r[:3])
  finally:registry.clear();registry.update(old)
 def test_pending(self):
  b=Broker(1000000,100,5,.01);it=Intent('X','1',(0,2),10,1000,100,{})
  self.assertFalse(b.submit(it,'2026'))
  b.settle([10,11,9,10,20000],'2026',(0,3),ack=False)
  self.assertGreater(b.wallet.frozen,0);self.assertTrue(b.submit(it,'2026'))
  x=AsOf((0,1),dict(now=1,future=2),dict(future=(1,1)))
  with self.assertRaises(ValueError):x.get('future')
  with self.assertRaises(ValueError):x.get('now',(0,2))
  self.assertEqual(b.submit(Intent('Y','2',(0,46),1,10,100,{}),'2026'),'late')
  self.assertEqual(sellable(100,[9,9,9,9,100000],.01,900,940,'2026'),0)
  self.assertEqual(cross(1000,100,[10,10,9,9,10000],.01,100)[0],0)
  self.assertEqual(cross(1000,100,[10,10,9,9,10000],.01,100,'equal')[0],100)
 def test_size(self):
  from unittest.mock import patch
  d='2024-01-01';b=Limits(1030,1140,980,1140,1)
  with patch('core.portfolio.fees',return_value=(700,0,0,0)):
   self.assertEqual(highest(b,110000,10000,d,0,100),1046)
   self.assertEqual(size(1047,b,110000,10000,d,0,100),0)
   self.assertEqual(sell(1140,100,d,0)-buy(1040,100,d,0),8600)
   self.assertEqual(buy(1040,100,d,0)-sell(980,100,d,0),7400)
   self.assertEqual([sell(j,100,d,0)-buy(1040,100,d,0) for j in [942,1139,1030]],[-11200,8500,-2400])
  for f in [100,221,314,708,1004]:
   for r in [None,0,1,1.5]:
    b=Limits(f,f+140,f-50,f+130,r)
    self.assertEqual(highest(b,980000,18000,d,5,100),max([j for j in range(f,f+141) if size(j,b,980000,18000,d,5,100)]+[0]))
  self.assertEqual(size(1000,Limits(900,1050,850,1100,None),100000,500,d,5,100),0)
  self.assertEqual(fees(1000000,'2022-04-28',True,5),(500,20,1000,500))
  self.assertEqual(fees(1000000,'2022-04-29',True,5)[1],10)
  self.assertEqual(fees(1000000,'2023-08-28',True,5)[2],500)
