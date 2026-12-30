from signals import *
from lab.book import portfolio, public, savebook, detail
from lab.entry import plan,recheck,execute
from lab.holding import holding
from strategies.rebound_reaccel import Rebound
from core.portfolio import size,highest,Limits

CAPITAL=P['cash_cny']*100
RULES=SPEC['rules']+['off'+pair for pair in PAIRS]
SEGS=['train','select','review','extension','whole']

def config(rule,ratio,scenario):
    v=V.copy()
    if rule!='M_E':
        v.update(model='line',ratio=ratio)
    if scenario=='equal':
        v.update(scenario='equal')
    if scenario=='bp10':
        v.update(bp=10)
    return v

def variants():
    for scenario in SPEC['stress']:
        for rule in ['M_E']+RULES:
            for ratio in ([1] if rule=='M_E' else SPEC['ratios']):
                name=f'{rule}_{ratio}_{scenario}'
                yield name,rule,ratio,scenario,config(rule,ratio,scenario)

def eligible(x,seg):
    return x if seg=='whole' else x[x.segment.eq(seg)&x.in_period]

def independent(m,z,agent,end,store,tag):
    """Per event, with no shared capital. Never asks for a report past segment end."""
    bp=agent.v['bp']
    day=m.d[z.D]
    bd=agent.bounds(z,True,limits(z.pc,0,day)[1]-1)
    p=tick(z.C)
    dc=buy(p,100,day,bp)
    loss=dc-sell(bd.stress,100,day,bp)
    g=sell(bd.target,100,day,bp)-dc
    a=plan(m,agent,z,CAPITAL)
    dwhy=a['reason']
    info=dict(D_reason=dwhy,D_price=p,D_S=bd.stress,D_H=bd.target,
              loss100=loss,G100=g,can_lot=bool(bd.stress>0 and dc<=CAPITAL and 0<loss<=a['budget']),
              D_approved=not dwhy,E_approved=False,submitted=False,mature=z.W+P['maturity']<=end,
              base_ok=z.base_ok,pool=z.pool,structure=z.structure,limit=z.limit,bound=z.bound)
    if not dwhy:
        q=a['Dqty']
        info.update(D_loss=buy(p,q,day,bp)-sell(bd.stress,q,day,bp),D_G=sell(bd.target,q,day,bp)-buy(p,q,day,bp))
        assert z.base_ok and 0<info['D_loss']<=a['budget'] and info['D_G']>0
        if a['day']>end:
            a['reason']='cut'
        else:
            a=recheck(m,agent,z,a,CAPITAL)
            info['E_approved']=not a['reason']
    if not a['reason']:
        assert a['G']>0 and 0<a['loss']<=a['budget'] and a['F']<a['P']/100<a['H']
        info['submitted']=True
        a=execute(m,agent,a,CAPITAL)
    if a['q']:
        a=holding(m,agent,a,end,False)
        detail(a,tag,store)
    return dict(**tag,**public(a),**info)

def fund(m,x,seg,store):
    end=periods(m)[seg][1]
    base=eligible(x,seg)
    # All D (including rejections) in first.parquet. All plausible orders here, including unknown amount.
    cand=base[base.bound|base.base_ok].copy()
    labels=cand.to_dict('records')
    rows=list(cand.itertuples(index=False))
    accounts=[]
    for name,rule,ratio,scenario,v in variants():
        groups=collections.defaultdict(list)
        agent=Rebound(P,v)
        source='M_E' if rule=='M_E' else 'N'
        origin=f'{source}_{ratio}_{scenario}'
        if rule==source:
            events=[independent(m,z,agent,end,store,dict(variant='ind_'+name,segment=seg)) for z in rows]
            store['ind'].extend(events)
            memo[seg,origin]=events
        events=memo[seg,origin]
        passed=[]
        for z,f,r in zip(rows,labels,events):
            if rule=='M_E' or f['pass_'+rule]:
                groups[z.D].append(z)
                passed.append(r)
        acc=portfolio(m,agent,groups,seg,name,store)
        resolved=[r for r in passed if r['q'] and r['exit_day']>=0]
        ready=[r for r in resolved if r['mature'] and not r['unknown']]
        acc.update(rule=rule,ratio=ratio,scenario=scenario,
                   candidates=sum(r['base_ok'] for r in passed),ind_D=sum(r['D_approved'] for r in passed),
                   ind_submit=sum(r['submitted'] for r in passed),ind_fill=sum(r['q']>0 for r in passed),
                   ind_n=len(resolved),ind_net=sum(r['pnl'] for r in resolved),
                   mature_n=len(ready),symbols=len({r['s'] for r in ready}),
                   months=len({m.d[r['W']][:7] for r in ready}))
        accounts.append(acc)
    return accounts

memo={}
def lock(summ):
    f=P['evidence_floor']
    decision={'allowed':None,'protocol_hash':digest(HERE/'protocol.json'),'thresholds':f}
    for seg in ['train','select']:
        b={a['rule']:a for a in summ if a['segment']==seg and a['scenario']=='strict' and a['ratio']==0}
        # N is an upper bound on *independent* strict fills, never on funded fills.
        decision[seg]={k:{j:b[k][j] for j in ['mature_n','symbols','months','net','dd','n']} for k in ['ABC','N']}
        for key in ['ABC','N']:
            r=b[key]
            if r['mature_n']<f['informative_events'] or r['symbols']<f['symbols'] or r['months']<f['active_months']:
                decision.setdefault('insufficient',[]).append(seg+'_'+key)
    if decision.get('insufficient'):
        decision['reason']='成熟的独立严格成交覆盖不足。禁止拟合。所有组合只用于固定对照。'
    elif b['ABC']['net']>max(0,b['N']['net']) and b['ABC']['dd']<=min(b['N']['dd'],P['drawdown_guard']):
        decision['allowed']='ABC'
    else:
        decision['reason']='未通过核查账户要求'
    return decision

def run_books(m,x):
    memo.clear()
    store=collections.defaultdict(list)
    summ=[]
    for seg in SEGS:
        if seg=='review':
            chosen=lock(summ)
            save(m.out/'lock.json',chosen)
            print('pre-review lock',chosen.get('allowed'),flush=True)
        summ.extend(fund(m,x,seg,store))
        print('done',seg,flush=True)
    memo.clear()
    tab=pd.DataFrame(summ)
    for r in [0,1]:
        idx=tab.ratio.eq(r)
        t=tab[idx]
        ref=t[t.rule=='N'].set_index(['scenario','segment']).net
        tab.loc[idx,'vs_N']=t.net.to_numpy()-ref.reindex(pd.MultiIndex.from_frame(t[['scenario','segment']])).to_numpy()
    tab['vs_N']=tab.vs_N.astype(int)
    tab['ratio_gain']=tab.net-tab.merge(tab[tab.ratio.eq(1)],on=['scenario','segment','rule'],suffixes=('','_1'),how='left').net_1
    write(tab,m.out/'summary.parquet')
    savebook(m.out,store)
    return tab
