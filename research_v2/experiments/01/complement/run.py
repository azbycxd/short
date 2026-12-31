"""Five D/BC cash accounts. Replay twice per execution assumption, never splice a ledger."""
import sys, pickle, csv
from collections import defaultdict
from pathlib import Path

HERE=Path(__file__).resolve().parent
WORK=HERE/'work'
LQ=HERE.parent/'liquidity'
sys.path.insert(0,str(LQ))
from accounts import policy,portfolio,SCENARIOS
from credit import apply_dates
from core.data import np,pd,write
from core.execution import tick

CAPITAL=1_000_000
NAMES={1:'原BC',2:'回升强相对弱',3:'相对强回升弱',4:'两类互补',5:'同时强'}
MODE={'strict':'严格','equal':'同价可成'}
NAV='name seg i cash frozen due q px nav id lock'.split()

def groups():
    # Use signal-time fields only. BC admits a single observed component when the other is absent.
    x=pd.read_parquet(LQ/'明细/信号连续值.parquet',columns=(
        'id code s W D arm F H L U A Rlo near C high low O pc shares gate amount prevamt '
        'D_date E_date score_B score_C pass_BC').split())
    assert x.id.is_unique and x.D.is_monotonic_increasing
    assert x.pass_BC.eq(x[['score_B','score_C']].mean(axis=1).gt(.5)).all()
    b,c=x.score_B,x.score_C
    x['kind']=np.select([(b>.5)&(c<.5),(c>.5)&(b<.5),(b>.5)&(c>.5)],[2,3,5],default=0)
    x.loc[~x.pass_BC,'kind']=0
    prior=HERE.parent/'weak_change'/'work'/'signals.parquet'
    if prior.exists():
        w=pd.read_parquet(prior,columns=['id','pass_BC','side']).set_index('id').loc[x.id]
        assert np.array_equal(w.pass_BC,x.pass_BC)
        assert np.array_equal(w.side,np.select([x.kind==2,x.kind==3],['1','2'],default='0'))
    bc=x[x.pass_BC]
    print('D pool',len(x),'BC',len(bc),bc.kind.value_counts().to_dict(),flush=True)
    return {j:bc if j==1 else bc[bc.kind.isin([2,3] if j==4 else [j])] for j in NAMES}

def replay(m,seq,j,mode,skip=()):
    mm,agent=policy(m,'D',mode)
    byday=defaultdict(list)
    for z in seq.itertuples(index=False):
        if z.id not in skip:
            byday[z.D].append(z)
    meta=dict(account=j,mode=mode,stress=bool(skip))
    state=defaultdict(list)
    label=f'{j}_{mode}_{int(bool(skip))}'
    r=portfolio(mm,agent,byday,'whole',label,state)
    nav=pd.DataFrame(state['nav'],columns=NAV)
    fills=state['fills']
    assert not r['first_gap'] and not r['open'],(r['first_gap'],r['open'])
    assert (nav.cash>=0).all() and (nav.cash+nav.due+nav.q*nav.px==nav.nav).all()
    assert r['net']==sum(a['pnl'] for a in fills)==nav.nav.iat[-1]-CAPITAL
    assert not {a['id'] for a in state['orders']}&set(skip)
    for a in fills:
        bar=mm.bars[a['s'],a['day']][2]
        assert a['decision']==1 and a['confirmed']==2 and a['day']==a['D']+1
        assert a['price']==tick(bar[0]) and (a['price']<a['P'] or (mode=='equal' and a['price']==a['P']))
        assert 0<a['q']<=min(a['planned'],int(bar[4]*.01)) and not a['q']%100
        assert 0<a['loss']<=a['budget'] and a['G']>0 and a['P']<=a['pmax']
        assert a['exit_day']>a['day'] and a['pnl']==a['day1']+a['gap']+a['later']+a['div']-a['fees']
    win=sorted((a for a in fills if a['pnl']>0),key=lambda a:(-a['pnl'],a['day'],a['code']))
    exposure=nav.q*nav.px
    paid=sum(a['paid'] for a in fills)
    r.update(**meta,candidates=len(seq)-len(skip),skipped='|'.join(skip),deploy=(exposure/nav.nav).mean(),
             invested=paid,fees=sum(a['fees'] for a in fills),wins=len(win),days=len(nav),
             pos=sum(a['pnl'] for a in win),best=win[0]['pnl'] if win else 0,
             top2=sum(a['pnl'] for a in win[:2]),equal=sum(a['reason']=='equal' for a in state['orders']))
    print(label,'trades',r['n'],'net',r['net']/100,'dd',round(100*r['dd'],3),'due',nav.due.max(),flush=True)
    missing={(z['code'],m.d[z['i']]) for z in state['rights'] if not z['pay']}
    return r,nav,fills,[a['id'] for a in win[:2]],missing

def load_market():
    with (LQ/'work'/'market.bin').open('rb') as f:m=pickle.load(f)
    m.out=WORK
    m.holdres={}
    apply_dates(m)
    for path in (WORK/'pay').glob('*.csv'):
        with path.open(encoding='utf-8-sig') as f:
            for z in csv.DictReader(f):
                key=m.ids[z['code']],m.md.get(z['dividOperateDate'])
                if key in m.bonus and z['dividPayDate']:
                    cash,split,_,notice=m.bonus[key]
                    m.bonus[key]=cash,split,z['dividPayDate'],notice
    return m

def run():
    WORK.mkdir(exist_ok=True)
    sets=groups()
    m=load_market()
    all_runs={}
    missing=set()
    for mode in SCENARIOS:
        for j,seq in sets.items():
            base=replay(m,seq,j,mode)
            assert len(base[3])==2
            # These are the two highest net winners in THIS funded account, not in a fixed-capital sample.
            stress=replay(m,seq,j,mode,base[3])
            for k,case in enumerate([base,stress]):
                all_runs[j,mode,k]=case[:4]
                missing.update(case[4])
    if missing:print('payment timestamps needed',sorted(missing),flush=True)
    write(pd.DataFrame([v[0] for v in all_runs.values()]),WORK/'summary.csv')
    write(pd.concat([v[1] for v in all_runs.values()],ignore_index=True),WORK/'nav.parquet')
    write(pd.DataFrame([a for v in all_runs.values() for a in v[2]]),WORK/'fills.parquet')
    write(sets[1],WORK/'candidates.parquet')
    pd.DataFrame(sorted(missing),columns=['code','date']).to_csv(WORK/'missing_pay.csv',index=False)
    # Regression check only, after replay is complete.
    prior=pd.read_csv(HERE.parent/'weak_change'/'核心账户对照.csv')
    for mode,word in [('strict','严格'),('equal','同价可能成交')]:
        r=all_runs[1,mode,0][0]
        ref=prior[prior.区间.eq('全期')&prior.撮合.eq(word)&prior.方案.eq('A')].iloc[0]
        assert (r['net'],r['filled'],r['orders'])==(round(100*ref.净利润元),ref.成交,ref.申报)
    print('Original BC matched. Checks passed.',flush=True)

def credit():
    table=pd.read_csv(WORK/'summary.csv',keep_default_na=False)
    nav=pd.read_parquet(WORK/'nav.parquet')
    fills=pd.read_parquet(WORK/'fills.parquet')
    dirty=set(nav.loc[nav.due>0,'name'])
    if not dirty:return
    m=load_market()
    seq=groups()
    for j,z in table.iterrows():
        if z.variant not in dirty:continue
        skipped=z.skipped.split('|') if z.skipped else []
        r,nv,fl,top,unpaid=replay(m,seq[z.account],z.account,z['mode'],skipped)
        assert not unpaid and nv.due.max()==0
        if not z.stress:
            partner=table.variant.eq(f"{z.account}_{z['mode']}_1")
            if table.loc[partner,'skipped'].iat[0]!='|'.join(top):
                table.loc[partner,'skipped']='|'.join(top)
                dirty.update(table.loc[partner,'variant'])
        print(z.variant,'old',z.net,'new',r['net'],flush=True)
        table.loc[j,:]=[r[k] for k in table.columns]
        nav=pd.concat([nav[nav.name!=z.variant],nv],ignore_index=True)
        fills=pd.concat([fills[fills.variant!=z.variant],pd.DataFrame(fl)],ignore_index=True)
    write(table,WORK/'summary.csv')
    write(nav,WORK/'nav.parquet')
    write(fills,WORK/'fills.parquet')

if __name__=='__main__':
    if '--credit' in sys.argv:credit()
    else:run()
