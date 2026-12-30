from source import *
import itertools
from features.relative import relative

PAIRS = [''.join(pair) for pair in itertools.permutations('ABC',2)]
ITEMS = {'A':['shallow','decel'], 'B':['advance','retain'], 'C':['pre','current']}
def raw(m,z):
    """Daily bars only. Scale all close-to-close distances to D yuan."""
    s,i = z.s,z.D
    t = m.valid[s]
    t = t[t.searchsorted(z.G):t.searchsorted(i,'right')]
    k = int(t.searchsorted(z.K))
    assert t[k]==z.K and t[-1]==i and k==z.pull_days
    c = m.c[s,t]*m.f[s,t]/m.f[s,i]
    A = z.A
    a = dict(shallow=-z.giveback, fall_speed=(c[0]-c[k])/k/A,
             advance=(c[-1]-c[k])/z.rise_days/A, closeK=c[k],
             above=(z.C-z.F)/A, retain=(z.C-z.F)/(z.high-z.F) if z.high-z.F>=.005 else np.nan,
             overnight=(z.O-z.pc)/A, body=(z.C-z.O)/A, delta=(z.C-z.pc)/A,
             up_days=int((np.diff(c[k:])>eps).sum()), advance_vs_fall=(c[-1]-c[k])/z.rise_days/A-(c[0]-c[k])/k/A)
    def effort(label,b,e):
        if e<=b:
            return
        change=(c[b]-c[e])/A
        amt=m.amt[s,t[b+1:e+1]].sum()/1e8 if t[e]<m.post else np.nan
        a['drop_'+label]=change/(e-b)
        a['amount_'+label]=amt/(e-b)
        a['eff_'+label]=change/amt if amt>1e-6 else np.nan
    h=k//2
    if h:
        effort('early',0,h)
        effort('late',k-h,k)
        a['decel']=a['drop_early']-a['drop_late']
        a['flow_diff']=a['amount_late']-a['amount_early']
    else:
        a['decel']=np.nan
    n=min(k,z.rise_days)
    effort('down',k-n,k)
    effort('rebound',k,k+n)
    snap,name,u=m.peers(s,z.W)
    assert s not in u and (not snap or snap<m.d[z.W])
    a.update(snapshot=snap,industry=name,npeer=len(u),prev_day=t[-2])
    for label,x,y,steps in [('fall',z.G,z.K,k),('pre',z.K,t[-2],z.rise_days-1),('current',t[-2],i,1)]:
        a[label]=a[label+'_alt']=np.nan
        if not steps:
            continue
        own=m.c[s,y]*m.f[s,y]/(m.c[s,x]*m.f[s,x])-1
        ix=m.ix.close.iat[y]/m.ix.close.iat[x]-1
        valid=u[m.ok[u,x] & m.ok[u,y]]
        others=m.c[valid,y]*m.f[valid,y]/(m.c[valid,x]*m.f[valid,x])-1
        a['n_'+label]=len(valid)
        a['own_'+label]=100*own/steps
        a['market_'+label]=100*(own-ix)/steps
        # Sensitivity: same W members with complete valid quotes at all intervening market closes.
        for suff,obs in [('',others),('_alt',others[m.ok[valid,x:y+1].all(axis=1) & (m.st[valid,x]==0)])]:
            if len(obs)>=P['peer_min']:
                a['sector_'+label+suff]=100*(own-np.median(obs))/steps
                a[label+suff]=(a['market_'+label]+a['sector_'+label+suff])/2
    return a

def rank(frame):
    x=frame.copy()
    train=x.base_ok & x.segment.eq('train') & x.in_period
    refs=x.loc[train]
    prior=np.searchsorted(refs.D.to_numpy(),x.D.to_numpy())
    x['reference_n']=prior
    for col in sum(ITEMS.values(),[])+['current_alt','pre_alt']:
        values=x[col].to_numpy()
        sample=refs[col].to_numpy()
        r=np.full(len(x),np.nan)
        for n in np.unique(prior):
            hist=np.sort(sample[:n][np.isfinite(sample[:n])])
            if len(hist):
                ok=(prior==n)&np.isfinite(values)
                q=values[ok]
                r[ok]=(hist.searchsorted(q)+hist.searchsorted(q,'right'))/(2*len(hist))
        x['rank_'+col]=r
    for g,items in {**ITEMS,'alt':['pre_alt','current_alt']}.items():
        part=x[['rank_'+k for k in items]]
        x['score_'+g]=part.mean(axis=1)
        x['measured_'+g]=part.count(axis=1)
    scores=x[['score_'+g for g in 'ABC']].copy()
    scores.columns=list('ABC')
    for g in 'ABC':
        x['state_'+g]=np.select([scores[g].isna(),scores[g]>.5,scores[g]<.5],['unknown','above','below'],default='neutral')
    x['reverse_A']=np.select([x.decel.isna(),x.decel<0],['unknown','accelerating'],default='no')
    x['reverse_B']=np.where(x.advance<0,'falling','no')
    x['reverse_C']=np.select([x.current.isna(),x.current<0],['unknown','lagging'],default='no')
    for rule in SPEC['rules']:
        if rule=='AND':
            ok=scores.gt(.5).all(axis=1)
        elif rule=='N':
            ok=True
        elif rule=='PRE':
            ok=scores.assign(C=x.rank_pre).mean(axis=1)>.5
        else:
            ok=scores[list(rule)].mean(axis=1)>.5
        x['pass_'+rule]=ok
    x['joint']=scores.mean(axis=1)
    x['alt_pass']=scores.assign(C=x.score_alt).mean(axis=1)>.5
    for pair in PAIRS:
        weak,strong=pair
        exc=x.pass_ABC & (scores[weak]<.5) & (scores[strong]>.5) & scores.drop(columns=strong).mean(axis=1).le(.5)
        x['except_'+pair]=exc
        x['pass_off'+pair]=x.pass_ABC & ~exc
    return x

def prepare_signals(m,d):
    x=rank(pd.concat([d,pd.DataFrame([raw(m,z) for z in d.itertuples()])],axis=1))
    x['available_at']=x.D_date+' 15:00'
    x['first_price_time']=m.d[x.known]+' 15:00'
    for z in x[x.base_ok].itertuples():
        r=relative(m,z.s,z.W,z.D,False)
        np.testing.assert_allclose([z.res_pc,z.res_o],[r.get('res_pc',np.nan),r.get('res_o',np.nan)],equal_nan=True)
    write(x,m.out/'signals.parquet')
    return x
