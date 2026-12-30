"""Experiment 01. Same entry, execution, exit and portfolio functions as elastic_entry."""
from universe import *
from stage import WORK,supplement
from replay import independent,eligible,config,SEGS,PAIRS,RULES,Rebound,portfolio,rank,periods,savebook
from core.data import good,write
import pickle,collections,copy

SCENARIOS=('strict','equal')
BASES=['A','B','C','D','F','X']
BANDS=[k+str(j) for k in ['amt','cap'] for j in [1,2,3]]
SCORES=['score_'+g for g in 'ABC']
TRIALS=RULES[1:]
CAPITAL=1000000

def setup(m):
    y=pool()
    # Only these gates are changed. New ranking uses the same enlarged reference for all arms.
    y['base_ok']=True
    y['gate']=''
    y['pool']=''
    y['bound']=True
    y['known_turnover']=y.amount.where(y.amt_known)
    for z in y[~y.amt_known].itertuples():
        bar=m.bars.get((z.s,z.D))
        if bar is not None and good(bar[:47]):
            y.loc[z.Index,'known_turnover']=bar[:47,5].sum()
    y['amount']=y.known_turnover.fillna(0.)
    y['visible_y']=y.known_turnover/1e8
    y=rank(y)
    y['mature']=y.W+P['maturity']<=y.segment.map({k:e for k,(_,e) in periods(m).items()})
    y['symbol_new']=~y.code.isin(y[y.segment.eq('train') & y.in_period].code)
    refs=y[y.segment.eq('train') & y.in_period & y.fixed_q.gt(0)]
    cuts={}
    for key,src in [('amt','visible_y'),('cap','cap_y')]:
        q=refs[src].quantile([1/3,2/3]).tolist()
        cuts[key]=q
        y[key+'_band']=pd.cut(y[src],[-np.inf,*q,np.inf],labels=[key+str(j) for j in [1,2,3]]).astype('str')
    (WORK/'cuts.json').write_text(json.dumps(cuts,indent=2),'utf8')
    write(y,WORK/'signals.parquet')
    return y

def choose(y,key):
    if key=='A':return y[y.amt_ok&y.cap_ok]
    if key=='B':return y[y.cap_ok]
    if key=='C':return y[y.amt_ok]
    if key=='D':return y
    if key=='F':return y[y.bucket.eq('neither')]
    if key=='X':return y[y.bucket.ne('neither')]
    if key in BANDS:return y[y[key[:3]+'_band'].eq(key)]
    raise KeyError(key)

def policy(m,key,scenario):
    # plan() and recheck() both consult m.p. Lowering only the D field would leave E capped.
    mm=copy.copy(m)
    mm.p=dict(P)
    if key not in ['A','C']:mm.p['min_signal_amount_cny']=0
    if key not in ['A','B']:mm.p['min_total_cap_cny']=0
    agent=Rebound(mm.p,config('N',0,scenario))
    return mm,agent

def samples(m,y,seg,sc):
    # B shares E eligibility with A. D shares it with C, F, X and all diagnostics.
    # These independent scans reset capital per event. They never seed the portfolio.
    a=[]
    for key in ('B','D'):
        mm,ag=policy(m,key,sc)
        end=periods(mm)[seg][1]
        for z in choose(y,key).itertuples():
            row=independent(mm,z,ag,end,collections.defaultdict(list),dict(variant=key,segment=seg))
            assert row['D_approved']==bool(z.fixed_q)
            row.update(scenario=sc,bucket=z.bucket,cap_y=z.cap_y,amt_y=z.amt_y,visible_y=z.visible_y)
            a.append(row)
    records=pd.DataFrame(a)
    for key in 'variant id D_approved submitted q pnl unknown mature code W'.split():
        if key not in records:records[key]=None
    return records

def simulate(m,y,seg,sc,key,rule,ind,store):
    mm,ag=policy(m,key,sc)
    seq=choose(y,key)
    if rule!='N':seq=seq[seq['pass_'+rule]]
    groups=collections.defaultdict(list)
    for z in seq.itertuples():groups[z.D].append(z)
    name=f'{key}_{rule}_{sc}'
    order0=len(store['orders'])
    fill0=len(store['fills'])
    nav0=len(store['nav'])
    r=portfolio(mm,ag,groups,seg,name,store)
    od=store['orders'][order0:]
    fills=store['fills'][fill0:]
    # No assumption that a funded account can buy only the fixed-capital subset.
    submitted=[a for a in od if 'confirmed' in a]
    assert len(submitted)==r['orders']
    for a in submitted:
        assert a['G']>0 and a['loss']<=a['budget'] and a['planned']%100==0
        bar=m.bars.get((a['s'],a['day']))
        if bar is not None:
            a.update(first=bar[2,0],volume5=bar[2,4],provider=m.source.get((a['s'],a['day']),''),flag=m.qa.get((a['s'],a['day']),''))
            if a['q']:
                assert a['q']<=int(bar[2,4]*.01) and a['price']==tick(bar[2,0])
                assert a['price']<a['P'] or (sc=='equal' and a['price']==a['P'])
    prior=store['nav'][nav0:]
    assert len(prior)>0
    r['max_equity']=max(a[8] for a in prior)
    closed=[a for a in fills if a['exit_day']>=0]
    p=[a['pnl'] for a in closed]
    gross=sum(max(i,0) for i in p)
    base='B' if key in ('A','B') else 'D'
    u=ind[ind.variant.eq(base)&ind.id.isin(seq.id)]
    live=u[u.q.gt(0)&u.pnl.notna()&u.unknown.fillna('').eq('')&u.mature]
    for reason in ['equal','touch','above','thin','lost_line','touch_H','expensive','halt','break_L','size','no_lot']:
        r[reason]=sum(a['reason']==reason for a in od)
    r.update(group=key,rule=rule,scenario=sc,base=len(seq),ind_D=int(u.D_approved.sum()),
             ind_order=int(u.submitted.sum()),ind_fill=int(u.q.gt(0).sum()),ind_n=int(u.pnl.count()),
             ind_net=int(u.pnl.sum()),D_count=len(od),severe=sum(a['pnl']<=-a['budget'] for a in closed),
             losses=sum(i<0 for i in p),wins=sum(i>0 for i in p),gross_profit=gross,
             fees=sum(a['fees'] for a in fills),top3_pct=(r['net']-r['without3'])/gross if gross else np.nan,
             biggest=max(p,default=None),partial=sum(0<a['q']<a['planned'] for a in submitted),
             blocked=sum(a['blocked']>0 for a in fills),unknown_order=sum('?' in a['reason'] for a in od),
             uncertain=sum(bool(a['unknown']) for a in fills),mature=len(live),stocks=live.code.nunique(),
             months=len({m.d[j][:7] for j in live.W}))
    return r

def freeze(rows):
    report={}
    t=pd.DataFrame(rows)
    for grp in 'ABCD':
        eligible_rule=True
        proofs={}
        for seg in ['train','select']:
            g=t[t.group.eq(grp)&t.segment.eq(seg)&t.scenario.eq('strict')].set_index('rule')
            r,n=g.loc['ABC'],g.loc['N']
            proofs[seg]=[int(a) for a in (r.mature,r.stocks,r.months,r.net,n.net)]
            eligible_rule &= bool(r.mature>=100 and r.stocks>=30 and r.months>=12 and
                                  r.net>max(n.net,0) and r.dd<=min(n.dd,.2) and r.unknown_order+r.uncertain==0)
        report[grp]=dict(nominated=eligible_rule,evidence=proofs)
    (WORK/'locked.json').write_text(json.dumps(report,indent=2),'utf8')
    print('lock',report,flush=True)

def run(m,folder):
    m.out=folder
    m.holdres={}
    y=setup(m)
    rows=[]
    store=collections.defaultdict(list)
    for seg in SEGS:
        if seg=='review':freeze(rows)
        v=eligible(y,seg)
        tests=BASES+(BANDS if seg in ('select','review') else [])
        scan={}
        for sc in SCENARIOS:
            scan[sc]=samples(m,v,seg,sc)
            store['ind'].extend(scan[sc].to_dict('records'))
            for key in tests:
                r=simulate(m,v,seg,sc,key,'N',scan[sc],store)
                rows.append(r)
                if key in BASES:print(seg,sc,key,r['ind_D'],r['orders'],r['n'],r['net'],round(r['dd'],5),r['first_gap'],flush=True)
        # All unfiltered accounts in this time slice precede signal variants.
        for sc in SCENARIOS:
            for key in 'ABCD':
                for rule in TRIALS:
                    if rule.startswith('off') and key!='D':continue
                    rows.append(simulate(m,v,seg,sc,key,rule,scan[sc],store))
        print('finished',seg,len(rows),flush=True)
    t=pd.DataFrame(rows)
    t['increment']=t.net-t.merge(t[t.rule.eq('N')],on=['group','scenario','segment'],suffixes=('','_n'),how='left').net_n
    write(t,folder/'summary.csv')
    savebook(folder,store)
    write(y,folder/'signals.parquet')
    print('range',t.max_equity.max(),'missing',t.unknown_order.sum(),t.uncertain.sum(),'n',len(t),flush=True)

if __name__=='__main__':
    with (WORK/'market.bin').open('rb') as f:m=pickle.load(f)
    if '--extra' in sys.argv:supplement(m)
    folder=WORK/'replay'
    folder.mkdir(exist_ok=True)
    run(m,folder)
