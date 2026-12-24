from engine import *
import os,sys,hashlib
plan=json.loads(Path('plan.json').read_text())
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def dump(d,out,name):
 if isinstance(d,list):d=pd.DataFrame(d)
 if not len(d.columns):d=pd.DataFrame(columns=['id'])
 d.to_csv(out/(name+'.csv'),index=False,encoding='utf-8-sig',float_format='%.8f')
def plain(a):return {k:v for k,v in a.items() if not k.startswith('_')}
def tail(v):
 x=np.sort(np.array(v,dtype=float));x=x[np.isfinite(x)]
 return np.mean(x[:max(1,math.ceil(len(x)*.05))]) if len(x) else np.nan
def metric(x):
 if not isinstance(x,pd.DataFrame):x=pd.DataFrame(x)
 if not len(x) or 'pnl' not in x:return dict(n=0,amount=0)
 x=x[x.pnl.notna()];p=x.pnl;pos=p[p>0];neg=-p[p<0]
 return dict(n=len(x),stocks=x.code.nunique(),months=x.id.str[-10:-3].nunique(),amount=cents(p.sum()),mean=p.mean(),win=(p>0).mean(),rr=pos.mean()/neg.mean() if len(neg) else np.nan,worst=p.min(),es=tail(p),giveup=x.giveup.mean(),days=x.duration.mean(),large=int((p<-.03*x.paid).sum()),over=int((p<-x.budget).sum()))
def interval(b,name):
 a,e=plan['split'][name]
 return int(np.searchsorted(dates,a)),min(int(np.searchsorted(dates,e,side='right'))-1,b.last)
def scope(b,name):
 a,e=interval(b,name)
 return b.ev[b.ev.W.between(a,e)]
def independent(b,ev,rule='base',kind='next',mode='daily',capital=10000,risk=.01,bp=5,detail=False,cut=None):
 rows=[];states=[];alarms=[]
 for z in ev:
  if cut is not None and z.T+int(kind not in ('post','intra','intra_lag'))>cut:continue
  r=order(b,z,kind,capital,risk,bp)
  f=run(b,r,rule,mode,cut,detail)
  rows.append(plain(f));states.extend(f.get('_bars',[]));alarms.extend(f.get('_alerts',[]))
 return pd.DataFrame(rows),pd.DataFrame(states),pd.DataFrame(alarms)
def sortkey(z,kind):
 return (z.T,-(z.prevamt if np.isfinite(z.prevamt) else -1) if kind.startswith('intra') or kind=='post' else -z.amt,z.code)
def account(b,ev,seg,label='base',rule='base',kind='next',mode='daily',capital=10000,risk=.01,bp=5,pred=None):
 a,e=interval(b,seg);cash=capital
 obs=scope(b,seg);N=len(obs)
 events=[z for z in ev if a<=z.W and z.T<=e and z.T>=0]
 events.sort(key=lambda z:sortkey(z,kind))
 if kind.startswith('intra'):
  events.sort(key=lambda z:(z.T,intraday(b,z).get('signal_time','99:99')))
 equity=np.full(e-a+1,float(capital));balance=equity.copy();held=['']*len(equity)
 busy=-1;release='';trades=[];blockers=[];free_at='99:99'
 for z in events:
  if z.T+int(kind not in ('post','intra','intra_lag'))>e:continue
  now=z.T+int(kind not in ('post','intra','intra_lag'))
  meta=dict(id=z.id,segment=seg,strategy=label,day=now,code=z.code)
  if now<busy or (now==busy and (not kind.startswith('intra') or intraday(b,z).get('signal_time','00:00')<free_at)):
   blockers.append(dict(meta,status='occupied',by=release));continue
  r=order(b,z,kind,cash,risk,bp)
  if pred and not pred(z,r):blockers.append(dict(meta,status='filter'));continue
  if not r['q']:
   blockers.append(dict(meta,**plain(r)))
   if r['status'] in ('above_limit','equal?','thin'):
    busy=now;release=z.id;free_at=endtime(r['k']) if kind.startswith('intra') else '99:99'
   continue
  f=run(b,r,rule,mode,e,True)
  assert f['paid']<=cash+.0001
  busy=f['sell'] if f['sell']>=0 else e;release=z.id;free_at='99:99'
  if kind.startswith('intra') and not f['openpos']:
   if f['sell_time']=='open':free_at='09:35'
   else:free_at=endtime([hh(j) for j in range(48)].index(f['sell_time']))
  for j,mark in f['_path'].items():
   equity[j-a]=cents(cash+mark);balance[j-a]=cents(cash-r['paid']);held[j-a]=z.id
  if not f['openpos']:
   cash=cents(cash+f['pnl'])
   equity[busy-a:]=cash;balance[busy-a:]=cash
  trades.append({**meta,**plain(f),'postcash':balance[busy-a]})
 daily=pd.DataFrame(dict(segment=seg,strategy=label,date=dates[a:e+1],cash=balance,asset=(equity-balance).round(2),equity=equity,cumulative=(equity-capital).round(2),id=held))
 assert np.allclose(daily.cash+daily.asset,daily.equity) and abs(daily.cumulative.iat[-1]-sum(z['mark'] for z in trades))<.011
 group=metric(trades);p=[z['pnl'] for z in trades if not z['openpos']]
 streak=prev=devour=0;winners=[]
 for amount in p:
  if amount<0:
   prev+=1;streak=max(streak,prev);acc=0
   for n,y in enumerate(reversed(winners)):
    acc+=y
    if acc<=-amount:devour=max(devour,n+1)
    else:break
  else:prev=0;winners.append(amount)
 neteq=cents(equity[-1]-capital)
 dd=1-equity/np.maximum.accumulate(equity)
 summary=dict(**group,segment=seg,strategy=label,capital=capital,opps=N,net=neteq,per_w=neteq/N if N else np.nan,dd=max(dd),dd_date=dates[a+np.argmax(dd)],missed=sum(z['status']=='occupied' for z in blockers),worst_streak=streak,max_prior_wins_erased=devour,open=len(trades)-len(p),cash=balance[-1],unrealized=cents(neteq-sum(p)),without3=cents(neteq-sum(sorted([x for x in p if x>0],reverse=True)[:3])),in_market=float(np.mean(balance<equity)))
 return summary,trades,daily,blockers
def boot(obs,diffs):
 months=pd.period_range(obs.day.min()[:7],obs.day.max()[:7],freq='M').astype(str)
 g=pd.DataFrame({'p':obs.id.map(diffs).fillna(0),'month':obs.day.str[:7]}).groupby('month').p.agg(['sum','size']).reindex(months,fill_value=0)
 rng=np.random.default_rng(plan['seed'])
 start=rng.integers(0,len(g)-2,(plan['blocks'],math.ceil(len(g)/3)))
 idx=(start[:,:,None]+np.arange(3)).reshape(plan['blocks'],-1)[:,:len(g)]
 d=g['sum'].to_numpy()[idx].sum(1)/g['size'].to_numpy()[idx].sum(1)
 return dict(w=len(obs),calendar=len(g),event_months=int((g['size']>0).sum()),mean=g['sum'].sum()/len(obs),lower=np.quantile(d,.025),upper=np.quantile(d,.975))
def paired(obs,x,y,label):
 def pnl(a):return a.set_index('id').pnl.dropna() if 'pnl' in a else pd.Series(dtype=float)
 valid=obs[~obs.id.isin(set(x.loc[x.get('openpos',pd.Series(False,index=x.index)).eq(True),'id'])|set(y.loc[y.get('openpos',pd.Series(False,index=y.index)).eq(True),'id']))]
 a=pnl(x[x.id.isin(valid.id)]);b=pnl(y[y.id.isin(valid.id)]);delta=a.sub(b,fill_value=0)
 return dict(strategy=label,nA=len(a),nB=len(b),both=len(a.index.intersection(b.index)),onlyA=a[~a.index.isin(b.index)].sum(),onlyB=b[~b.index.isin(a.index)].sum(),delta=delta.sum(),months=delta.index.str[-10:-3].nunique(),**boot(valid,delta))
def attach(b,d):
 v=b.ev.drop(columns=[c for c in b.ev.columns if c in d.columns and c!='id'])
 return d.merge(v,on='id',how='left')
def cut(x,k,edges):
 a=x[k]
 return pd.Series(np.where(a.isna(),0,np.searchsorted(edges,a,side='left')+1),index=x.index)
FEATURES='drop fall_days rally rally_days recover pullback pull_days perday giveback shrink low_change speed renew eff gap gap_share index_dn index_up peer_dn peer_up vol5 space room ratio'.split()
def prule(z,r,conditions):
 for k,sign,lim in conditions:
  val=r.get(k,getattr(z,k,np.nan))
  if not np.isfinite(val) or not (val>lim if sign=='high' else val<=lim):return False
 return True
def table(x,seg,edges):
 rows=[]
 for k,lim in edges.items():
  g=cut(x,k,lim)
  for j,d in x.groupby(g):
   rows.append(dict(segment=seg,feature=k,bin=j,minimum=d[k].min(),maximum=d[k].max(),**metric(d)))
   for year,group in d.groupby(d.day.str[:4]):
    rows.append(dict(segment=seg,year=year,feature=k,bin=j,minimum=group[k].min(),maximum=group[k].max(),**metric(group)))
 return rows
def choose(b,out):
 # This function never reads any holdout outcome.
 train={};gains=[];obs={};ev={};base={};summaries={};rat=[];raw={}
 for seg in ['train','select']:
  obs[seg]=scope(b,seg);a,e=interval(b,seg)
  ev[seg]=list(obs[seg][(obs[seg].pool=='signal')&(obs[seg]['T']<e)].itertuples())
  x=independent(b,ev[seg],cut=e)[0];raw[seg]=x;base[seg]=attach(b,x[x.pnl.notna()])
  summaries[seg]=account(b,ev[seg],seg)[0]
 edges={k:base['train'][k].dropna().quantile([.2,.4,.6,.8]).tolist() for k in FEATURES if base['train'][k].notna().sum()>0}
 for k,sign in plan['candidates'].items():
  if k not in edges:continue
  bins=[4,5] if sign=='high' else [1,2]
  lim=edges[k][2 if sign=='high' else 1]
  passed=True
  for seg,x in base.items():
   g=cut(x,k,edges[k]);means=[x[g==j].pnl.mean() for j in bins]
   pred=lambda z,r:prule(z,r,[(k,sign,lim)])
   score=account(b,ev[seg],seg,k,pred=pred)[0]
   diff=paired(obs[seg],x[g.isin(bins)],raw[seg],k)
   if seg=='train':passed=all(y>max(0,x.pnl.mean()) for y in means)
   else:passed=passed and all(y>0 for y in means) and score['net']>max(0,summaries[seg]['net']) and diff['lower']>0
   gains.append(dict(segment=seg,k=k,mean1=means[0],mean2=means[1],net=score['net'],pass_to_next=passed,**diff))
  if passed:rat.append((score['net'],k,sign,lim))
 winners=sorted(rat,reverse=True)[:2]
 conds=[list(a[1:]) for a in winners]
 if len(conds)>1 and account(b,ev['select'],'select',pred=lambda z,r:prule(z,r,conds))[0]['net']<=winners[0][0]:conds=conds[:1]
 use=True
 for seg,x in base.items():
  for rule in ['time1','time2','time3']:
   y=independent(b,ev[seg],rule,cut=interval(b,seg)[1])[0];z=account(b,ev[seg],seg,rule,rule)[0];diff=paired(obs[seg],y,raw[seg],rule)
   use=use and diff['mean']>0 and (seg=='train' or rule!='time2' or (diff['lower']>0 and z['net']>max(0,summaries[seg]['net'])))
   gains.append(dict(segment=seg,k=rule,net=z['net'],**diff))
 dump(gains,out,'selection')
 decision=dict(conditions=conds,exit='time2' if use else 'base',entry='next',opening='daily',edges=edges,plan=sha('plan.json'),daily=sha(D/'features.parquet'))
 (out/'lock.json').write_text(json.dumps(decision,indent=2))
 return decision
