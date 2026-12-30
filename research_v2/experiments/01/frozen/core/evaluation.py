"""Pair independent experiments on a common calendar; never shuffle portfolio paths."""
import numpy as np,pandas as pd,math
def tail(x):
 x=np.asarray(x);x=x[np.isfinite(x)]
 return np.mean(np.sort(x)[:math.ceil(.05*len(x))]) if len(x) else np.nan
def blocks(dates,deltas,start,end,config):
 a=pd.Period(start,'M');b=pd.Period(end,'M');n=b.ordinal-a.ordinal+1
 if n<config['bootstrap']['months'] or not len(deltas):return np.nan,np.nan
 if not np.any(deltas):return 0.,0.
 month=dates.astype('datetime64[M]').astype(int)-a.ordinal
 width=config['bootstrap']['months']
 rng=np.random.default_rng(config['seed'])
 ix=rng.integers(0,n-width+1,(config['bootstrap']['replicates'],math.ceil(n/width)))
 ix=(ix[:,:,None]+np.arange(width)).reshape(len(ix),-1)[:,:n]
 counts=np.bincount(month,minlength=n)[ix].sum(1)
 sums=np.bincount(month,weights=deltas,minlength=n)[ix].sum(1)
 return np.quantile(sums[counts>0]/counts[counts>0],[.025,.975])
def paired(ids,dates,symbols,a,b,start,end,cfg):
 mask=np.isfinite(a.net)&np.isfinite(b.net)
 both=mask&a.hit&b.hit;left=mask&a.hit&~b.hit;right=mask&~a.hit&b.hit
 valid=both|left|right
 x=a.net[mask];y=b.net[mask];diff=x-y
 common=(a.net[both]-b.net[both]).sum();new=a.net[left].sum();lost=-b.net[right].sum()
 assert diff.sum()==common+new+lost
 l,u=blocks(dates[mask],diff,start,end,cfg)
 floor=cfg['evidence_floor'];count=int(valid.sum());ns=len(set(symbols[valid]));nm=len(set(dates[valid].astype('datetime64[M]')))
 def concentration(by):
  sums=pd.Series((a.net[valid]-b.net[valid])).groupby(by[valid]).sum().abs()
  return sums.max()/sums.sum() if sums.sum()>0 else np.nan
 return dict(N=len(ids),known=mask.sum(),both=both.sum(),left=left.sum(),right=right.sum(),neither=mask.sum()-count,unknown=(~mask).sum(),info=count,symbols=ns,months=nm,
  informative=count>=floor['informative_events'] and ns>=floor['symbols'] and nm>=floor['active_months'],A=x.sum(),B=y.sum(),common=common,new=new,lost=lost,delta=diff.sum(),mean=diff.mean() if len(diff) else np.nan,
  lower=l,upper=u,es=tail(a.net[valid]-b.net[valid]),year_weight=concentration(dates.astype('datetime64[Y]').astype(int)),stock_weight=concentration(symbols))
