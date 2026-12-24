from analysis import *
def trace_hold(b,states,orders):
 # Paired next open vs one extra session from each close. Includes the close that locks.
 from features import peers
 ev=b.ev[b.ev.id.isin(states.id)]
 _,prices,ci,bydate=peers(b.x,ev)
 meta=ev.set_index('id').to_dict('index');lookup=orders.set_index('id').to_dict('index')
 rows=[]
 for z in states.itertuples():
  a=meta[z.id];r=lookup[z.id];c=a['code'];i=z.i
  if i>=b.last:continue
  def sell(j):
   q=z.shares;div=0
   for k in range(i+1,b.last+1):
    d,s=b.bonus.get((c,k),(0,0));div+=cents(q*d*.8);q=round(q*(1+s))
    if k>=j and open_ok(b.day(c,k),k):return k,cents(net(b.day(c,k)[0],q,k)+div)
   return -1,np.nan
  e,p=sell(i+1);l,u=sell(i+2)
  peer=np.nan
  if a['snapshot'] in bydate:
   ids=bydate[a['snapshot']][1].get(a['industry'],np.array([],int));ids=ids[ids!=ci[c]]
   rel=prices[i,ids]/prices[i-1,ids]-1;rel=rel[np.isfinite(rel)]
   if len(rel)>=5:peer=100*(prices[i,ci[c]]/prices[i-1,ci[c]]-1-np.median(rel))
  rows.append(dict(id=z.id,i=i,held=z.held,new=z.new,profit=z.profit,locked=z.locked,peer=peer,early=e,late=l,delta=cents(u-p) if np.isfinite(u-p) else np.nan))
 return pd.DataFrame(rows)
def gapbin(v):
 return pd.cut(-v.gap.round(8),[-np.inf,.0000001,1,2,3,5,np.inf],labels=['flat/up','0-1','1-2','2-3','3-5','5+'],right=False)
def go(b,out,lock):
 main=[];eq=[];blocks=[];sums=[];alltr=[];comp=[];bins=[];group=[];many=[];annual=[];contr=[];conditions=lock['conditions']
 for seg in plan['split']:
  a,e=interval(b,seg)
  obs=scope(b,seg)
  ev=list(obs[(obs.pool=='signal')&(obs['T']<e)].itertuples())
  tests=[('base','base','next',10000,.01,5),('chosen',lock['exit'],'next',10000,.01,5),('20k','base','next',20000,.01,5),('risk50','base','next',10000,.005,5),('double','base','next',10000,.01,10),('equal','base','equal',10000,.01,5),('residual','base','residual',10000,.01,5),('partial','base','half_fill',10000,.01,5)]
  tests+=[(s,s,'next',10000,.01,5) for s in ('raw','nextday','T3','time1','time2','time3','protect','both')]
  if conditions:tests+=[('chosen_double',lock['exit'],'next',10000,.01,10)]
  orig=None
  for label,rule,kind,cap,risk,bp in tests:
   pred=(lambda z,r:prule(z,r,conditions)) if label.startswith('chosen') else None
   s,t,d,miss=account(b,ev,seg,label,rule,kind,'daily',cap,risk,bp,pred)
   sums.append(s);main.extend(t);eq.append(d);blocks.extend(miss)
   if seg=='whole' and label in ['equal','residual','partial','double']:continue
   trades,states,alerts=independent(b,ev,rule,kind,'daily',cap,risk,bp,label=='base',e)
   if pred:
    ok=[pred(z,r) for z,r in zip(ev,trades.to_dict('records'))]
    trades=trades.loc[ok].copy()
   if label=='base':
    orig=trades.copy()
    x=attach(b,trades[trades.pnl.notna()])
    bins.extend(table(x,seg,lock['edges']))
    if seg=='whole':
     dump(attach(b,trades),out,'orders');dump(states,out,'decisions');dump(alerts,out,'openings')
     h=trace_hold(b,states,trades)
     dump(h,out,'hold')
     h=h[h.delta.notna()].copy()
     h['peerStrong']=np.where(h.peer.isna(),'?',np.where(h.peer>0,'yes','no'));h['profitable']=h.profit>0
     m=[]
     for k in ['held','new','peerStrong','profitable','locked']:
      for val,z in h.groupby(k):
       m.append(dict(state=k,value=val,n=len(z),avg=z.delta.mean(),worse=(z.delta<0).mean(),es=tail(z.delta)))
     dump(m,out,'hold_summary')
     alerts['band']=gapbin(alerts)
     alerts['rest']=(alerts.close-alerts.opened)*alerts.shares
     dump(alerts.groupby(['first','band','alert'],observed=True).agg(n=('i','size'),gap=('gap_yuan','sum'),after=('rest','sum'),principal=('from_cost','sum')).reset_index(),out,'gaps')
     no=[]
     for z in trades[trades.status=='cannot_lot'].itertuples():
      x1=b.day(z.code,z.buy);x2=b.day(z.code,z.T+3)
      no.append(dict(id=z.id,price=x1[0],close=x1[3],ret=100*(x2[0]*x2[8]/x1[0]/x1[8]-1) if x2 is not None else np.nan))
     dump(no,out,'unaffordable')
    limit=lock['edges']['space'][2];sc=x.space>limit;rr=x.ratio>=1.5
    for k,mask in {'all':x.q>0,'no_U':x.U.isna(),'exhausted':x.space<=0,'common':x.U.notna(),'space':sc,'ratio':rr,'both':sc&rr,'shrink':x.shrink<1,'vol13':x.vol5>=1.3,'peerDown':x.peer_dn>0,'peerUp':x.peer_up>0,'peerBoth':(x.peer_dn>0)&(x.peer_up>0),'Rheld':x.Rheld,'belowH':x.belowH}.items():
     y=x.loc[mask.eq(True)].copy()
     group.append(dict(segment=seg,filter=k,planned_loss=y.loss.mean(),hit_min=(y.touch=='U').sum(),hit_max=y.touch.isin(['both','U']).sum(),fail_min=(y.touch=='fail').sum(),fail_max=y.touch.isin(['both','fail']).sum(),**metric(y)))
     if k in ('space','ratio','both'):
      pool=x[x.U.notna()].copy()
      cmp=[]
      for bucket,sub in pool.groupby(pd.cut(pool.loss,[0,40,60,80,90,100,1e9]),observed=True):
       n=sub.id.isin(y.id).sum();cmp.append(sub.sample(n,random_state=700))
      matched=pd.concat(cmp)
      group.append(dict(segment=seg,filter=k+'_matched',planned_loss=matched.loss.mean(),**metric(matched)))
      comp.append(dict(segment=seg,**paired(obs,y,orig,k)))
      test=lambda z,r: (k=='ratio' or r.get('space',-np.inf)>limit) and (k=='space' or r.get('ratio',-np.inf)>=1.5)
      sums.append(account(b,ev,seg,k,pred=test)[0])
    for name,sign in plan['candidates'].items():
     thresh=lock['edges'][name][2 if sign=='high' else 1];mask=(x[name]>thresh if sign=='high' else x[name]<=thresh)
     comp.append(dict(segment=seg,**paired(obs,x[mask],orig,name)))
     sums.append(account(b,ev,seg,name,pred=lambda z,r:prule(z,r,[(name,sign,thresh)]))[0])
   trades['strategy']=label;trades['segment']=seg
   many.append(dict(segment=seg,strategy=label,**metric(trades)))
   if label not in ('base','equal','residual','partial','double','20k','risk50'):comp.append(dict(segment=seg,**paired(obs,trades,orig,label)))
   if label in ['base','chosen','time1','time2','time3','protect','both','nextday','raw']:
    alltr.append(trades)
    merged=trades[['id','pnl']].merge(orig[['id','pnl']],on='id',suffixes=['','_base']).dropna()
    delta=merged.pnl-merged.pnl_base
    contr.append(dict(segment=seg,strategy=label,n=len(delta),better=int((delta>0).sum()),saved=delta[delta>0].sum(),worse=int((delta<0).sum()),miss=-delta[delta<0].sum(),net=delta.sum()))
    for yr,sub in trades.groupby(trades.id.str[-10:-6]):
     annual.append(dict(segment=seg,strategy=label,year=yr,**metric(sub)))
 dump(pd.concat(alltr,ignore_index=True),out,'independent')
 for tabledata,name in [(main,'fills'),(pd.concat(eq),'equity'),(blocks,'missed'),(sums,'accounts'),(many,'performance'),(comp,'paired'),(bins,'quintiles'),(group,'filters'),(annual,'years'),(contr,'exit_delta')]:dump(tabledata,out,name)
 filled=pd.DataFrame(main);z=filled[filled.strategy=='base']
 dump(z.groupby(['segment','code']).pnl.agg(['size','sum']).reset_index(),out,'concentration')
if __name__=='__main__':
 out=Path(sys.argv[1]);out.mkdir(exist_ok=True)
 b=Book(False)
 lock=choose(b,out)
 go(b,out,lock)
