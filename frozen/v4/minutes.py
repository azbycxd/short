from collect import *
class Reader:
 def __init__(self,s):self.s=s
 def recv(self,n):
  data=self.s.recv(n)
  if not data:raise ConnectionError('server closed connection')
  return data
 def __getattr__(self,key):return getattr(self.s,key)
def login():
 import baostock.common.context as ctx
 r=bs.login()
 if r.error_code=='0':ctx.default_socket=Reader(ctx.default_socket)
 return r
def fetch():
 socket.setdefaulttimeout(25)
 with open('min.csv') as f:jobs=list(csv.reader(f))
 if 'tail' in sys.argv:jobs=[j for j in jobs if j[2]>'2026-09-24']
 jobs=[(c,s,e) for c,s,e in jobs if not (root/'min'/f'{c}_{s}_{e}.csv.gz').exists()]
 if not jobs:return
 assert login().error_code=='0'
 start=time.time()
 for i,(c,s,e) in enumerate(jobs):
  for j in range(3):
   try:
    x=cache('min/'+c+'_'+s+'_'+e,lambda:bars(c,s,e,True))
    if i<10 or i%100==0:print(i,c,s,len(x),round(time.time()-start,2),flush=True)
    break
   except Exception as ex:
    print('failed',c,s,ex,flush=True)
    if j==2 or any(t in str(ex) for t in ['权限','次数','限制','频率','上限']):return
    time.sleep(3)
    if login().error_code!='0':return
 bs.logout()
if __name__=='__main__':fetch()
