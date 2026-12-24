from analysis import *
from daily import gapbin
def complete(row):
 return row['status']!='minute?' and (row['status']!='filled' or (not row['openpos'] and not row['unknown']))
def result(b,ev,rule,kind,mode='daily',**kw):
 return [run(b,order(b,z,kind,**kw),rule,mode) for z in ev]
def frame(rows):return pd.DataFrame([plain(r) for r in rows])
def alerts(b,ev,out):
 r={name:result(b,ev,rule,'next',mode) for name,rule,mode in [('raw','raw','daily'),('daily','base','daily'),('wait','base','wait'),('fast','base','fast'),('repair','base','repair')]}
 audit=[];first=[];no=0;miss=0;common=[]
 for i,z in enumerate(ev):
  w=r['wait'][i]
  if w['status']!='filled':continue
  if not all(complete(r[k][i]) for k in r):miss+=1;continue
  common.append(z)
  a=next((a for a in w['_alerts'] if a['alert']),None)
  if a is None:no+=1;continue
  base=dict(a,code=z.code,wait=w['pnl'],wait_sell=w['sell'],raw=r['raw'][i]['pnl'],daily=r['daily'][i]['pnl'],wait_reason=w['why'])
  base['recovered0945']=base.pop('repair')
  base['postopen']=cents((a['earliest']-a['opened'])*a['shares']) if a['earliest'] is not None else np.nan
  for name in ['fast','repair']:
   u=r[name][i]
   base[name]=u['pnl'];base[name+'_delta']=cents(u['pnl']-w['pnl']);base[name+'_why']=u['why'];base[name+'_day']=u['sell'];base[name+'_time']=u['sell_time'];base[name+'_px']=u['sell_px']
  first.append(base)
 for name,a in r.items():
  for row in a:
   if row.get('q'):audit.append(dict(action=name,**plain(row)))
 dump(audit,out,'alarm_routes')
 x=pd.DataFrame(first);summary=[];ids={z.id for z in common}
 if len(x):
  x['band']=gapbin(x)
  for label,part in [('all',x),('first',x[x['first']]),('later',x[~x['first']])]+list(x.groupby('band',observed=True)):
   for k in ('fast','repair'):
    diff=part[k+'_delta'];rev=(part.close>=part.H-1e-7)&(diff<0)
    summary.append(dict(group=label,mode=k,n=len(part),stocks=part.code.nunique(),months=part.id.str[-10:-3].nunique(),gap=part.gap_yuan.sum(),gap_only_loss=part.gap_yuan.clip(upper=0).sum(),postopen=part.postopen.sum(),saved=diff.clip(lower=0).sum(),cost=-diff.clip(upper=0).sum(),delta=diff.sum(),repairs=rev.sum(),missed=-diff[rev].sum(),es_wait=tail(part.wait),es_new=tail(part[k]),noalarm=no,missing=miss))
 dump(x,out,'first_alarm');dump(summary,out,'alarm_summary')
 acc=[];tr=[]
 for k in r:
  if k in ['raw','daily']:mode='daily'
  else:mode=k
  s,t,_,_=account(b,common,'whole',k,'raw' if k=='raw' else 'base','next',mode)
  acc.append(s);tr+=t
 dump(acc,out,'alarm_account');dump(tr,out,'alarm_fills')
 shrink=[]
 for z in common:
  full=order(b,z);half=order(b,z,risk=.005)
  origin=run(b,full,mode='wait');reduced=run(b,half,mode='wait')
  a=next((a for a in origin['_alerts'] if a['alert']),None)
  if a is None:continue
  shrink.append(dict(id=z.id,full_q=full['q'],half_q=half['q'],gap=a['gap_yuan'],
   first_gap=a['first'],hypothetical_half_gap=a['gap_yuan']*half['q']/full['q'],original=origin['pnl'],
   reduced=reduced.get('pnl',0),same_holding=any(h['i']==a['i'] for h in reduced.get('_alerts',[]))))
 dump(shrink,out,'precut')
def compare(b,out,lock):
 full=b.active();ev=[z for z in full if (z.code,z.T) in b.bars]
 rejects=pd.DataFrame(b.reject,columns=['code','date','why'])
 dump(rejects,out,'minute_rejects')
 cov=[]
 for z in full:
  m=b.bars.get((z.code,z.T))
  cov.append(dict(id=z.id,T=dates[z.T],present=m is not None,prior5=sum((z.code,i) in b.bars for i in range(z.T-5,z.T)),next12=sum((z.code,i) in b.bars for i in range(z.T+1,min(z.T+13,b.last+1))),pool=z.pool,amount_ratio=m[:,5].sum()/z.amt if m is not None else None))
 dump(cov,out,'minute_coverage')
 sums=[];timing=[];diag=[];acc=[];details=[];bytime=[];match=[]
 for rule in ['T3','base']:
  m='daily' if rule=='T3' else 'wait'
  res={kind:result(b,ev,rule,kind,m) for kind in ('intra','intra_lag','next')}
  for kind,rows in res.items():
   for z,r in zip(ev,rows):details.append(dict(rule=rule,stand=z.stood,**plain(r)))
   sums.append(dict(rule=rule,scope='own',kind=kind,eligible=len(rows),**metric(frame([a for a in rows if complete(a)]))))
  valid=np.array([all(complete(res[k][i]) for k in ('intra','next')) for i in range(len(ev))])
  obs=[z for z,v in zip(ev,valid) if v]
  for kind in ('intra','next','intra_lag'):
   x=frame([a for a,v in zip(res[kind],valid) if v and complete(a)])
   sums.append(dict(rule=rule,scope='common',kind=kind,eligible=len(x),**metric(x)))
   s,t,_,_=account(b,obs,'whole',kind,rule,kind,m);acc.append(dict(rule=rule,**s))
   for a in t:timing.append(dict(rule=rule,**a))
   if kind=='intra':
    for window,y in x[x.signal_time.notna()].groupby(lambda i:'AM' if x.signal_time[i]<'12' else 'PM' if x.signal_time[i]<'14:30' else 'late'):
     bytime.append(dict(rule=rule,time=window,signals=len(y),**metric(y)))
  for z,a,d,v in zip(ev,res['intra'],res['next'],valid):
   if not v:continue
   af=a['status']=='filled';df=d['status']=='filled'
   state='both' if af and df else 'close_fail' if af and not z.stood else 'next_missed' if af and z.pool=='signal' else 'intra_only_other' if af else 'next_only' if df else 'neither'
   match.append(dict(rule=rule,id=z.id,pool=z.pool,group=state,A=a.get('pnl',0),B=d.get('pnl',0),time=a.get('signal_time'),T=dates[z.T],H=z.H,C=z.C,price=a.get('price'),limit=d.get('P'),next_status=d['status'],next_open=b.day(z.code,z.T+1)[0] if b.day(z.code,z.T+1) is not None else np.nan))
 x=pd.DataFrame(match)
 dump(x,out,'timing_pairs')
 if len(x):
  x['delta']=x.A-x.B
  dump(x.groupby(['rule','group']).agg(n=('id','size'),intra=('A','sum'),next=('B','sum'),delta=('delta','sum')).reset_index(),out,'timing_delta')
 dump(details,out,'minute_orders');dump(sums,out,'timing_summary');dump(acc,out,'timing_accounts');dump(timing,out,'timing_fills');dump(bytime,out,'bytime')
 alerts(b,[z for z in full if z.pool=='signal'],out)
 postev=[z for z in full if z.pool=='signal' and z.T>=POST]
 rows=[]
 for rule in ('T3','base'):
  for a in result(b,postev,rule,'post'):
   rows.append(dict(rule=rule,queue='unknown',**plain(a)))
 dump(rows,out,'post_if_filled')
if __name__=='__main__':compare(Book(),Path(sys.argv[1]),json.loads((Path(sys.argv[1])/'lock.json').read_text()))
