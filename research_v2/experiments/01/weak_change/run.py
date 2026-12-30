"""Weak-side change on the frozen D/BC book. No access to future outcomes in feature generation."""
from pathlib import Path
import sys, json, pickle, collections
HERE=Path(__file__).resolve().parent
LQ=HERE.parent/'liquidity'
PREV=LQ/'明细'
OUT=HERE/'work'
sys.path.insert(0,str(LQ))
from accounts import policy, eligible, portfolio, savebook, SEGS, SCENARIOS, periods
from credit import apply_dates
from core.data import pd,np,write
from core.execution import tick,sell
from features.relative import segment
SPEC=json.loads((HERE/'protocol.json').read_text('utf8'))
TESTS=SPEC['tests'][1:]
EPS=1e-10
DIRECTIONS=('1','2')
CAL=pd.read_csv(HERE.parent/'main/calendar.csv').date.to_numpy()
def save(p,obj):
    p.write_text(json.dumps(obj,indent=2,ensure_ascii=False,default=lambda a:a.item())+'\n','utf8')

def point(m,z):
    s,i=z.s,z.D
    t=m.valid[s]
    j=t.searchsorted(i,'right')
    t=t[max(0,j-4):j]
    assert t[-1]==i and z.W<i and z.A>0
    snap,industry,peers=m.peers(s,z.W)
    assert s not in peers and (not snap or snap<m.d[z.W])
    row=dict(id=z.id)
    for a,b,k in zip(t[-2::-1],t[:0:-1],('0','1','2')):
        # Do not cross a data hole. Suspended symbols have no imaginary flat returns.
        if not np.all(m.trade[s,a+1:b]==0):continue
        stock=(m.c[s,b]*m.f[s,b]-m.c[s,a]*m.f[s,a])/m.f[s,i]/z.A
        vs_market,vs_sector,n=segment(m,s,a,b,peers)
        rel=50*(vs_market+vs_sector)
        row['date'+k]=m.d[b]
        row['prev'+k]=m.d[a]
        row['n'+k]=n
        row['halt'+k]=int(b-a-1)
        row['move'+k]=stock
        row['rel'+k]=rel
    if 'move0' in row:
        np.testing.assert_allclose([row['move0'],row['rel0']],[z.delta,z.current],atol=1e-8,rtol=1e-8,equal_nan=True)
    return row

def features(m):
    d=pd.read_parquet(PREV/'信号连续值.parquet')
    assert d.id.is_unique and d.D.is_monotonic_increasing
    assert (d.pass_BC==d[['score_B','score_C']].mean(axis=1).gt(.5)).all()
    # Discard old downstream metadata; never use an old fill to construct the pool.
    cols=('id code s W D arm F H L U A Rlo near C high low O pc shares gate amount prevamt '
          'D_date E_date segment in_period fixed_q score_A score_B score_C pass_BC delta current '
          'advance retain pre snapshot industry rise_days').split()
    x=d[cols].merge(pd.DataFrame([point(m,z) for z in d.itertuples()]),on='id',validate='1:1')
    assert len(x)==len(d) and x.D.is_monotonic_increasing
    x['side']=np.select([x.pass_BC & x.score_B.gt(.5)&x.score_C.lt(.5),
                         x.pass_BC & x.score_C.gt(.5)&x.score_B.lt(.5)],['1','2'],default='0')
    for k in ['rel','move']:
        x[k+'_avg']=(x[k+'1']+x[k+'2'])/2
        x[k+'_diff']=x[k+'0']-x[k+'_avg']
    x['speed']=np.where(x.side.eq('1'),x.rel0,x.move0)
    x['change']=np.where(x.side.eq('1'),x.rel_diff,x.move_diff)
    x.loc[x.side.eq('0'),['speed','change']]=np.nan
    cols=['q25','q50','q75']
    x[cols]=np.nan
    x['history']=0
    thresholds={}
    for side in DIRECTIONS:
        tr=x[x.side.eq(side)&x.in_period&x.segment.eq('train')&x.change.gt(EPS)]
        thresholds[side]=dict(count=len(tr),cuts=np.quantile(tr.change,[.25,.50,.75]).tolist())
        for idx in x.index[x.side.eq(side)]:
            n=tr.D.searchsorted(x.at[idx,'D'])
            x.at[idx,'history']=int(n)
            if n:
                assert tr.D.iloc[n-1]<x.at[idx,'D']
                x.loc[idx,cols]=np.quantile(tr.change.to_numpy()[:n],[.25,.5,.75])
    x['B_pass']=x.speed.gt(EPS)
    x['C_pass']=x.B_pass&x.change.gt(EPS)
    for c in cols:
        x['D'+c[1:]+'_pass']=x.C_pass & x.change.ge(x[c]-EPS)
    x['band']=np.select([x.side.eq('0'),x.speed.isna(),~x.B_pass,x.change.isna(),~x.C_pass,x.q25.isna(),
                         x.D75_pass,x.D50_pass,x.D25_pass],
                        ['其他','缺测','非正','缺测','正但未改善','无历史','P75以上','P50至75','P25至50'],default='正至P25')
    save(OUT/'thresholds.json',thresholds)
    write(x,OUT/'signals.parquet')
    print('thresholds',thresholds,flush=True)
    print(x[x.side.ne('0')].groupby('side').agg(total=('id','size'),speed=('speed','count'),change=('change','count'),
            short=('rise_days',lambda v:sum(v<3)),fixed=('fixed_q',lambda v:sum(v>0))),flush=True)
    return x

def masks(x):
    base=x.pass_BC
    tests={'A':base}
    for side in DIRECTIONS:
        for variant in TESTS:
            sel=base & (~x.side.eq(side)|x[variant+'_pass'])
            assert sel[~x.side.eq(side)].equals(base[~x.side.eq(side)])
            tests[side+variant]=sel
    return tests

def nominate(rows):
    lock={}
    for side in DIRECTIONS:
        good=[]
        for rule in TESTS:
            a,b,c=[rows[seg,sc,side+rule] for seg,sc in [('train','strict'),('select','strict'),('select','equal')]]
            if (a['inc']>0 and b['inc']>0 and b['net']>0 and b['dd']<=rows['select','strict','A']['dd']+1e-12
                and c['inc']>=0):
                good.append(side+rule)
        lock[side]=good[0] if good else None
    return lock

def run(m,x):
    store=collections.defaultdict(list)
    lookup=dict(zip(x.id,x.itertuples(index=False)))
    rules=masks(x)
    rows={}
    def account(seg,sc,label):
        g=collections.defaultdict(list)
        mm,agent=policy(m,'D',sc)
        for oid in eligible(x[rules[label]],seg).id:
            z=lookup[oid]
            g[z.D].append(z)
        start=len(store['orders'])
        f0=len(store['fills'])
        name=label+'_'+sc
        r=portfolio(mm,agent,g,seg,name,store)
        od=store['orders'][start:]
        fills=store['fills'][f0:]
        for a in od:
            if 'confirmed' not in a:continue
            assert a['decision']==1 and a['confirmed']==2
            assert a['F']<a['P']/100<a['H'] and a['P']<=a['pmax'] and a['planned']%100==0
            assert a['G']>0 and 0<a['loss']<=a['budget']
            bar=m.bars[a['s'],a['day']][2]
            a['first']=tick(bar[0])
            if a['q']:
                assert a['q']<=min(a['planned'],int(bar[4]*.01)) and a['price']==a['first']
                assert a['price']<a['P'] or (sc=='equal' and a['price']==a['P'])
        assert not r['first_gap'],(seg,sc,label,r['first_gap'])
        assert sum(v['mark'] for v in fills)==r['net']
        for v in fills:
            if v['exit_day']>=0:
                assert v['exit_day']>v['day']
                assert v['day1']+v['gap']+v['later']+v['div']-v['fees']==v['pnl']
        r.update(label=label,scenario=sc,inc=r['net']-rows.get((seg,sc,'A'),r)['net'],
                 equal=sum(o['reason']=='equal' for o in od),D_count=len(od))
        rows[seg,sc,label]=r
        return r
    for seg in SEGS:
        if seg=='review':
            lock=nominate(rows)
            save(OUT/'lock.json',lock)
            print('lock',lock,flush=True)
            if all(lock.values()):
                rules['joint']=rules[lock['1']]&rules[lock['2']]
                for earlier in ('train','select'):
                    for sc in SCENARIOS:account(earlier,sc,'joint')
        for sc in SCENARIOS:
            perf=[account(seg,sc,label) for label in rules]
            print(seg,sc,[(z['label'],z['n'],z['net']) for z in perf],flush=True)
    old=pd.read_csv(PREV/'账户对照_元.csv' if (PREV/'账户对照_元.csv').exists() else PREV/'账户对照.csv')
    baseline=old[(old['池']=='D') & (old['过滤']=='回升+相对')]
    for seg,cn in zip(SEGS,['训练','核查','复核','补充','全期']):
        for sc,kind in [('strict','严格'),('equal','同价可能成交')]:
            ref=baseline[(baseline['区间']==cn)&(baseline['撮合']==kind)].iloc[0]
            a=rows[seg,sc,'A']
            assert (a['net'],a['filled'],a['orders'])==(round(ref['账户净额']*100),ref['成交'],ref['申报'])
    write(pd.DataFrame(rows.values()),OUT/'summary.csv')
    savebook(OUT,store)
    path=pd.read_parquet(OUT/'nav.parquet')
    assert (path.cash>=0).all() and (path.cash+path.due+path.q*path.px==path.nav).all()
    print('OK, cash, baseline, timing, contribution. Unpaid peak (fen)',path.due.max(),flush=True)

if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    with (LQ/'work/market.bin').open('rb') as f:m=pickle.load(f)
    m.out=OUT
    m.holdres={}
    apply_dates(m)
    x=features(m)
    run(m,x)
