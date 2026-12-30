from replay import *
from core.replay import prefix

def path(m,z,end):
    """Price paths only. The first observable tradable bar after 09:40 is fixed in advance."""
    s=z.s
    i=z.D+1
    r={'id':z.id,'segment':z.segment,'E':i,'coverage':'cut','first_touch':'unknown'}
    if i>end:
        return r
    k=(s,i)
    b=m.bars.get(k)
    r.update(source=m.source.get(k,''),QA=m.qa.get(k,''),E_date=m.d[i])
    if m.trade[k]==0:
        return dict(r,coverage='halt')
    if b is None or not good(b[:3]) or min(b[1:3,4])<=0:
        return dict(r,coverage='missing')
    o=b[2,0]
    r.update(coverage='ok',first=o,at0940=b[1,3],above_M=b[1,3]>z.F*m.pc[k]/z.C+eps)
    for n in (1,3,5):
        t=i+n
        if t>end or not m.ok[s,t]:
            continue
        px=m.o[s,t]*m.f[s,t]/m.f[k]
        r['r'+str(n)]=100*(px/o-1)
        r['fee'+str(n)]=sell(tick(px),100,m.d[t],V['bp'])-buy(tick(o),100,m.d[i],V['bp'])
    if i+3<=end:
        touch='neither'
        for t in range(i,i+4):
            if m.trade[s,t]==0:
                continue
            if not m.ok[s,t]:
                touch='missing'
                break
            f=m.f[s,z.D]/m.f[s,t]
            if t==i:
                if not good(b[2:]):
                    touch='missing'
                    break
                hi,lo=b[2:,1].max(),b[2:,2].min()
            elif t==i+3:
                hi=lo=m.o[s,t]
            else:
                hi,lo=m.h[s,t],m.l[s,t]
            if hi>=z.H*f-eps or lo<z.L*f-eps:
                touch='both' if hi>=z.H*f-eps and lo<z.L*f-eps else ('H' if hi>=z.H*f-eps else 'L')
                break
        r['first_touch']=touch
    return r

def check_amount(m,x):
    # Audit only. Never change the frozen primary table or infer post-close turnover from the last packet.
    rows=[]
    for z in x[x.structure.eq('') & ~x.limit & x.pool.eq('amount?')].itertuples():
        b=m.bars.get((z.s,z.D))
        if b is not None and good(b[:47]):
            a=b[:47]
            amt=a[:,5].sum()
            lower=a[:,4]@a[:,2]
            upper=a[:,4]@a[:,1]
            good_amt=bool(np.all((a[:,5]+1>=a[:,4]*a[:,2])&(a[:,5]-1<=a[:,4]*a[:,1])))
        else:
            amt=lower=upper=np.nan
            good_amt=False
        rows.append(dict(id=z.id,day=z.D_date,source=m.source.get((z.s,z.D)),amount1455=amt,low_bound=lower,
                         upper_bound=upper,coherent=good_amt,reported=z.amount,threshold=min(amt,lower)>=P['min_signal_amount_cny']))
    checks=pd.DataFrame(rows)
    write(checks,m.out/'amount.csv')
    proxy=x[x.base_ok|x.id.isin(checks.loc[checks.threshold,'id'])].copy()
    # Only for the additional events, rank by turnover actually observed by 14:55.
    # No collisions with new names on this snapshot; assert that this cannot influence ordering.
    new=~proxy.base_ok
    assert not proxy.loc[new,'D'].isin(proxy.loc[~new,'D']).any() and proxy.loc[new,'D'].is_unique
    proxy.loc[new,'amount']=proxy.loc[new,'id'].map(checks.set_index('id').amount1455)
    proxy.loc[new,'gate']=''
    proxy.loc[new,'pool']=''
    proxy.loc[new,'base_ok']=True
    store=collections.defaultdict(list)
    out=[]
    for name,rule,ratio,scenario,v in variants():
        if scenario!='strict' or rule not in ('N','M_E','ABC'):
            continue
        agent=Rebound(P,v)
        groups=collections.defaultdict(list)
        for z in eligible(proxy,'review').itertuples():
            if rule=='M_E' or getattr(z,'pass_'+rule):
                groups[z.D].append(z)
        r=portfolio(m,agent,groups,'review',name,store)
        out.append(r)
    write(pd.DataFrame(out),m.out/'amount_test.csv')
    write(pd.DataFrame(store['orders']),m.out/'amount_orders.csv')

def diagnostic(m,x):
    base=x[x.in_period & x.base_ok]
    obs=pd.DataFrame([path(m,z,periods(m)[z.segment][1]) for z in base.itertuples()])
    write(obs,m.out/'paths.parquet')
    check_amount(m,x)
    a=base.merge(obs,on=['id','segment'])
    a['new_stock']=~a.code.isin(base[base.segment=='train'].code)
    a['year']=a.D_date.str[:4]
    summary=[]
    for seg,b in a.groupby('segment'):
        for g in ['A','B','C','joint']:
            key='score_'+g if g!='joint' else 'joint'
            bands=pd.cut(b[key],[-.01,1/3,2/3,1],labels=['low','mid','high']).astype('str').fillna('unknown')
            for label,k in [('all',pd.Series('all',index=b.index)),('year',b.year),('unseen',b.new_stock)]:
                for (sub,bin_),block in b.groupby([k,bands]):
                    y=block.r3.dropna()
                    summary.append(dict(segment=seg,group=g,slice=label,part=str(sub),band=bin_,n=len(block),
                                        n1=block.r1.count(),n3=len(y),n5=block.r5.count(),symbols=block.code.nunique(),
                                        mean1=block.r1.mean(),mean3=y.mean(),median3=y.median(),mean5=block.r5.mean(),
                                        positive=(y>0).sum(),negative=(y<0).sum(),fee3_yuan=block.fee3.mean()/100,
                                        H=(block.first_touch=='H').sum(),L=(block.first_touch=='L').sum()))
    write(pd.DataFrame(summary),m.out/'price_groups.csv')
    # Measure the raw axes separately. Bounds strictly from prior D, including ties.
    bins=[]
    for seg,b in a.groupby('segment'):
        for col in sum(ITEMS.values(),[]):
            k='rank_'+col
            for band,block in b.groupby(pd.cut(b[k],[-.01,1/3,2/3,1],labels=['low','mid','high']),observed=False):
                bins.append(dict(segment=seg,axis=col,band=str(band),n=len(block),raw_min=block[col].min(),
                                 raw_max=block[col].max(),n3=block.r3.count(),mean3=block.r3.mean(),
                                 negative=block.r3.lt(0).sum(),positive=block.r3.gt(0).sum()))
    write(pd.DataFrame(bins),m.out/'axes.csv')
