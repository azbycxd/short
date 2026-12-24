from analysis import *
def diagnostics(b,out):
 v=b.ev
 x=pd.read_parquet(D/'market.parquet')
 a=pd.read_csv(D/'basic.csv.gz')
 cc=a[(a.type==1)&a.code.str.startswith(('sh.60','sz.00'))&((a.outDate.isna())|(a.outDate>='2015'))].copy()
 codes=set(cc[cc.status==0].code);annual=[]
 for yr,z in x.groupby(pd.Series(dates[x.i],index=x.index).str[:4]):
  q=z[z.tradestatus==1]
  start=int(z.i.min());end=int(z.i.max())
  expect=sum(max(0,min(end+1,np.searchsorted(dates,str(r.outDate)) if pd.notna(r.outDate) else end+1)-max(start,np.searchsorted(dates,str(r.ipoDate)))) for r in cc.itertuples())
  annual.append(dict(year=yr,start=dates[start],end=dates[end],days=z.i.nunique(),stocks=z.code.nunique(),delisted=z[z.code.isin(codes)].code.nunique(),expected=expect,rows=len(z),traded=len(q),halt=int((z.tradestatus==0).sum()),ST=int((z.isST==1).sum()),bad_ohlc=int((q[['open','close','high','low']].isna().any(axis=1)|(q.low<=0)).sum()),bad_volume=int((q.volume.fillna(0)<=0).sum()),bad_amount=int((q.amount.fillna(0)<=0).sum()),missing_ST=int(q.isST.isna().sum())))
 dump(annual,out,'daily_coverage')
 take=v[v['T']>=0]
 f=[]
 for segment in plan['split']:
  obs=scope(b,segment);e=interval(b,segment)[1]
  eligible=obs[(obs['T']>=0)&(obs['T']<e)]
  for k,n in obs.status.value_counts().items():f.append(dict(segment=segment,step='W_outcome',reason=k,n=n))
  for k,n in eligible.pool.value_counts().items():f.append(dict(segment=segment,step='filter',reason=k,n=n))
  j=pd.read_csv(out/'independent.csv')
  j=j[(j.strategy=='base')&(j.segment==segment)]
  for k,n in j.status.value_counts().items():f.append(dict(segment=segment,step='order',reason=k,n=n))
  for k,n in j.why.value_counts().items():f.append(dict(segment=segment,step='exit',reason=k,n=n))
 dump(f,out,'funnel')
 diag=[]
 for k,z in [('W',v),('T',take),('pool',v[v.pool=='signal'])]:
  diag.append(dict(stage=k,n=len(z),names=z.code.nunique(),delisted=z.code.isin(codes).sum(),n_delisted=z[z.code.isin(codes)].code.nunique(),missing_share=z.shares.isna().sum(),missing_peer=z.peer_up.isna().sum(),missing_U=z.U.isna().sum(),proxy=z.amount_proxy.sum(),missing_turn=z.known_amount.isna().sum()))
 dump(diag,out,'coverage')
 deadline=POST-1
 plan['split']['pre']=['2024-01-01',dates[deadline]]
 ev=[z for z in v[v.pool=='signal'].itertuples() if z.T<deadline]
 w=[]
 for k in ['base','time1','time2','time3','nextday','protect','both']:
  w.append(account(b,ev,'pre',k,k)[0])
 dump(w,out,'strict')
 del plan['split']['pre']
 # Extra ranges and stock/year concentration. No param selection here.
 j=pd.read_csv(out/'orders.csv')
 j=j[j.pnl.notna()].copy()
 j['year']=j.id.str[-10:-6]
 r=[]
 for k,mask in [('held',j.Rheld.eq(True)),('nearer_top',j.space>0),('avg13',j.vol5>=1.3),('shrink',j.shrink<1),('both_peer',(j.peer_up>0)&(j.peer_dn>0)),('low_at_open',j.belowH.eq(True)),('lower_adjustment',j.low_change<0)]:
  for positive in [True,False]:
   y=j[mask==positive]
   if k=='both_peer':y=y.dropna(subset=['peer_dn','peer_up'])
   if k=='lower_adjustment':y=y.dropna(subset=['low_change'])
   if k=='nearer_top':y=y.dropna(subset=['space'])
   for yr,sub in y.groupby('year'):r.append(dict(feature=k,year=yr,flag=positive,**metric(sub)))
 dump(r,out,'condition_years')
if __name__=='__main__':diagnostics(Book(False),Path(sys.argv[1]))
