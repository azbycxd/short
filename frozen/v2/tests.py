import unittest,types
from engine import *
def day(o=10,c=10,pc=10,f=1):return np.array([o,max(c,o),min(c,o),c,pc,1e7,1e9,0,f])
def fake(o=10,c=10):
 t=900
 z=types.SimpleNamespace(T=t,code='test',W=t-2,id='test',H=9.9,A=.25,U=12,C=10,pool='signal',shares=4e9,ref=10)
 a={t:day(),t+1:day(o,c),t+2:day(9.6,9.7,c),t+3:day(10,10,9.7)}
 b=types.SimpleNamespace(day=lambda code,i:a.get(i),last=t+3,bars={},bonus={})
 return z,b,a
class Test(unittest.TestCase):
 def test_commission(self):
  self.assertEqual(fees(5,100,800)[0],5)
  self.assertEqual(fees(10,1000,md['2022-04-29'])[1],.1)
  self.assertEqual(fees(10,1000,md['2023-08-28'],True)[2],5)
 def test_zero(self):
  self.assertEqual(lots(10000,50,15,14,800),0)
  self.assertEqual(lots(10000,100,31,31,800),0)
 def test_gap(self):
  z,b,d=fake(9.8,9.5);r=order(b,z);self.assertTrue(r['belowH'])
  a=run(b,r);self.assertEqual(a['sell'],902);self.assertEqual(a['trigger'],901)
 def test_lock(self):
  z,b,d=fake(9.8,9.5);d[902]=day(8.55,8.55,9.5)
  a=run(b,order(b,z));self.assertEqual(a['sell'],903);self.assertEqual(a['block'],1)
  self.assertTrue(run(b,order(b,z),end=902)['openpos'])
 def test_clock(self):
  self.assertEqual(hh(24),'13:00');self.assertEqual(endtime(23),'11:30')
  self.assertEqual(endtime(46),'14:55')
  z,b,d=fake();m=np.tile([10.,10.,9.8,10.,1e6,3e8],(48,1));b.bars['test',900]=m
  self.assertEqual(intraday(b,z)['k'],2)
  z.pool='close_fail';self.assertEqual(order(b,z,'intra')['status'],'filled');self.assertEqual(order(b,z)['status'],'close_fail')
  m[:,5]=0;self.assertEqual(intraday(b,z)['status'],'no_signal')
  m[-2,5]=1e9;self.assertEqual(intraday(b,z)['status'],'too_late')
 def test_pair(self):
  z,b,d=fake(10,10)
  m=np.tile([9.6,10,9.5,9.8,1e6,1e7],(48,1));b.bars['test',902]=m
  r=order(b,z);r['budget']=500
  m[2,3]=10.;self.assertTrue(repaired(m[2,3],9.9,10))
  self.assertEqual(run(b,r,mode='fast')['sell_time'],'09:35')
  self.assertEqual(run(b,r,mode='repair')['sell'],903)
  m[2,3]=9.6;self.assertEqual(run(b,r,mode='repair')['sell_time'],'09:45')
 def test_rights(self):
  z,b,d=fake()
  d[902]=day(9.8,9.8,9.8,10/9.8);b.bonus['test',902]=(.2,0)
  r=order(b,z);a=run(b,r,end=902);self.assertEqual(a['dividend'],.16*r['q']);self.assertEqual(a['why'],'holding')
 def test_post(self):
  self.assertEqual(post(POST-1,False,True),'unavailable')
  self.assertEqual(post(POST,False,False),'unknown')
  self.assertEqual(post(POST,True,True),'halt')
  self.assertEqual(reached(12,9,11,10),'both')
 def test_tie(self):
  z,b,d=fake(10.1);self.assertEqual(order(b,z)['status'],'equal?');self.assertEqual(order(b,z,'equal')['status'],'filled')
 def test_h(self):
  n=58;d=pd.DataFrame(dict(i=np.arange(800,800+n),open=10.,high=10.2,low=9.8,close=10.,preclose=10.,f=1.,volume=1e6,amount=1e7,isST=0.))
  d.loc[40,['low','close']]=[8.,8.1];d.loc[41,['low','high','close','preclose']]=[8.2,9.5,9.4,8.1]
  d.loc[42:,['high','low','close','open']]=[9.3,8.7,9.,9.]
  d.loc[42,['high','close']]=[10.5,10.1];d.loc[44,'high']=9.8;d.loc[46,'high']=9.9
  d.loc[49,'high']=10.6
  row=scan('test',d)[0][0];self.assertEqual(row['T'],849);self.assertEqual(row['H'],10.5);self.assertTrue(row['smaller'])
 def test_future(self):
  z,b,d=fake();r=order(b,z);d[903]=day(8,8,8);self.assertEqual(r,order(b,z))
  x=getmarket()
  for code,d in x[x.code.isin(['sh.600000','sz.000001','sh.600030','sz.000002'])].groupby('code'):
   for cutoff in [1300,2050,2640]:
    v=scan(code,d[d.i<cutoff])[0];allv={r['W']:r for r in scan(code,d)[0]}
    for a in v:
     for k in (a if a['status']=='touch' else ['WH','WA','WU','W','G','B','R']):
      self.assertEqual(str(a[k]),str(allv[a['W']][k]))
 def test_raw_order_truncation(self):
  b=Book(False);stop=b.last
  rows=b.ev[(b.ev.pool=='signal')&(b.ev['T']<stop)].sample(40,random_state=807)
  for z in rows.itertuples():
   b.last=stop;r=order(b,z);b.last=z.T+1
   self.assertEqual(str(r),str(order(b,z)))
 def test_suspension(self):
  z,b,d=fake(9.8,9.5);del d[902]
  a=run(b,order(b,z));self.assertEqual(a['sell'],903);self.assertEqual(a['block'],1)
 def test_partial(self):
  z,b,d=fake();z.A=.05
  x=order(b,z);y=order(b,z,'half_fill')
  self.assertTrue(0<y['q']<x['q']);self.assertAlmostEqual(y['buy_fee'],sum(fees(y['price'],y['q'],901)))
if __name__=='__main__':unittest.main(verbosity=2)
