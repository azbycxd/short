from analysis import *
def go(out):
 get=lambda k:pd.read_csv(out/(k+'.csv'))
 v=pd.read_parquet(D/'features.parquet')
 alarms=get('first_alarm');t=get('timing_pairs');o=get('orders')
 acc=get('fills')
 paths=get('alarm_routes')
 minute_universe=set(get('minute_coverage').id)
 good=paths[paths.unknown.isna()&paths.pnl.notna()].groupby('id').size()
 unobserved=set(paths.id)-set(good[good==5].index)
 # Only features observable before or at the completed intraday signal bar.
 minute=get('minute_orders')
 signed=minute[(minute.kind=='intra')&(minute.signal_px.notna())].copy()
 signed=signed.merge(v[['id','L','K','giveback','rally','drop','pullback','perday','shrink','renew','peer_dn','index_dn','O','ref','shares','prevamt','G']],on='id')
 signed=signed.drop(columns=['renew'])
 signed['observed_mv']=signed.signal_px*signed.shares/1e8
 signed['signal_gap']=(signed.O/signed.ref-1)*100
 signed['rise_sessions']=signed['T']-signed.K-1+signed.k/48
 signed['signal_speed']=100*(signed.signal_px/signed.L-1)/signed.rise_sessions/signed.perday
 signed['price_per_100M']=(signed.signal_px/signed.ref-1)*1e10/signed.amount_at_signal
 signed['vol_bin']=np.where(signed.samevol.isna(),'missing',np.where(signed.samevol>=1.3,'ge1.3','lt1.3'))
 dump(signed,out,'observed_signals')
 ms=[]
 limits=json.loads((out/'lock.json').read_text())['edges']
 for rule,obs in signed.groupby('rule'):
  for key,f in [('rally',obs.rally>limits['rally'][2]),('giveback',obs.giveback<=limits['giveback'][1]),('signal_speed',obs.signal_speed>limits['speed'][2]),('peer_dn',obs.peer_dn>0),('samevol',obs.samevol>=1.3)]:
   for keep in [True,False]:
    pool=obs[(f==keep)&obs[key].notna()]
    good=pool[pool.unknown.isna() & pool.pnl.notna()]
    ms.append(dict(rule=rule,feature=key,passed=keep,signals=len(pool),**metric(good)))
 dump(ms,out,'minute_conditions')
 rows=[];groups=[];spreads=[];small=[]
 for seg,(a,b) in plan['split'].items():
  w=v[v.day.between(a,b)]
  def usable(x):return x[x.id.isin(w.id)]
  z=usable(alarms)
  z=z[(dates[z.wait_sell.astype(int)]<=b)&(dates[z.fast_day.astype(int)]<=b)&(dates[z.repair_day.astype(int)]<=b)]
  for k in ['fast','repair']:
   if not len(z):continue
   saved=z[k+'_delta'];lost=z[(z.close>=z.H-1e-7)&(saved<0)]
   known=w[(w.day>='2020-01-01')&~w.id.isin(unobserved)&~w.pool.str.endswith('?')]
   rows.append(dict(segment=seg,method=k,n=len(z),stocks=z.code.nunique(),active=z.id.str[-10:-3].nunique(),raw_delta=saved.sum(),gap=z.gap_yuan.sum(),gap_loss=z.gap_yuan.clip(upper=0).sum(),postopen=z.postopen.sum(),avoided=saved.clip(lower=0).sum(),worse=-saved.clip(upper=0).sum(),rebound_count=len(lost),rebound_cost=-lost[k+'_delta'].sum(),tail_base=tail(z.wait),tail_after=tail(z[k]),**boot(known,z.set_index('id')[k+'_delta'])))
  for name in ['base','T3']:
   g=usable(t[t.rule==name]);g=g[g['T']<=b]
   if not len(g):continue
   used=g[g.group!='neither']
   known=w[(w.day>='2020-01-01')&~w.id.isin(minute_universe-set(g.id))&~w.pool.str.endswith('?')]
   groups.append(dict(segment=seg,rule=name,pairs=len(g),fills=len(used),names=used.id.str[:9].nunique(),months=used.id.str[-10:-3].nunique(),cash_A=g.A.sum(),cash_B=g.B.sum(),**boot(known,(g.set_index('id').A-g.set_index('id').B))))
  sample=usable(o)
  for col in ['shock','locked_shock']:
   d=sample[sample[col].notna()]
   spreads.append(dict(segment=seg,kind=col,n=len(d),over=(d[col]>d.budget).sum(),mean=d[col].mean(),p95=d[col].quantile(.95),max=d[col].max()))
  q=acc[(acc.segment==seg)&(acc.strategy=='base')].copy()
  for year,x in q.groupby(q.id.str[-10:-6]):
   small.append(dict(segment=seg,year=year,**metric(x)))
 dump(rows,out,'alarm_segments');dump(groups,out,'timing_segments');dump(spreads,out,'risk_pressure');dump(small,out,'account_years')
 routes=paths.pivot(index='id',columns='action',values='pnl')
 ok=paths[paths.unknown.isna()&paths.pnl.notna()].groupby('id').size();routes=routes.loc[ok[ok==5].index].copy()
 routes['hard_close']=routes.daily-routes.raw;routes['hard_intraday']=routes.wait-routes.daily
 dump(routes.reset_index(),out,'hard')
 after=get('post_if_filled');post=[]
 for rule,part in after.groupby('rule'):
  p=part.pnl.dropna();profit=p[p>0].sum();loss=-p[p<0].sum()
  post.append(dict(rule=rule,signals=len(part),could_fill=(part.status=='filled').sum(),queue_verified=0,closed=len(p),all=p.sum(),best=profit,worst=-loss,win_fill_to_loss_fill=loss/profit if profit>0 else np.nan))
 dump(post,out,'post_bounds')
 # No requirement that a paired example be profitable in either arm.
 examples=[]
 for kind,x in [('saved',alarms[alarms.fast_delta>0].nlargest(1,'fast_delta')),('rebound',alarms[(alarms.close>=alarms.H)&(alarms.fast_delta<0)].nsmallest(1,'fast_delta'))]:
  for z in x.itertuples():examples.append(dict(category=kind,id=z.id,day=dates[z.i],prev=z.prev,open=z.opened,H=z.H,close=z.close,signal=z.fast_time,fill=z.fast_px,early=z.fast,wait=z.wait,wait_day=dates[z.wait_sell],delta=z.fast_delta,gap=z.gap_yuan))
 for z in t[(t.rule=='T3')&(t.group=='next_missed')&(t.next_status=='above_limit')&(t.A>0)].nlargest(1,'A').itertuples():
  examples.append(dict(category='timing',id=z.id,day=z.T,H=z.H,close=z.C,signal=z.time,fill=z.price,early=z.A,limit=z.limit,next_open=z.next_open,delta=z.A))
 dump(examples,out,'examples')
if __name__=='__main__':go(Path(sys.argv[1]))
