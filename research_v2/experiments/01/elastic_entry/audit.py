"""Second ledger: decimal component rounding, exhaustive lots, reconstructed cash from executions."""
from replay import *
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
from core.execution import cross
from core.replay import prefix

def half(v):
    return int(v.quantize(Decimal(1),rounding=ROUND_HALF_UP))

@lru_cache(None)
def cashflow(p,q,day,bp,side):
    v=Decimal(int(p)*int(q))
    transfer=Decimal('0.00002' if day<'2022-04-29' else '0.00001')
    tax=Decimal('0.001' if day<'2023-08-28' else '0.0005')
    fees=max(500,half(v*Decimal('.00025')))+half(v*transfer)+half(v*int(bp)/10000)
    return int(v)-fees-half(v*tax) if side else int(v)+fees

@lru_cache(None)
def all_lots(p,b,cash,risk,day,bp):
    if not (b.stress>0 and max(b.floor,b.stress)<p<=b.ceiling and p<b.target):
        return (0,None,None)
    answer=(0,None,None)
    for q in range(100,int(cash)//int(p)+1,100):
        cost=cashflow(p,q,day,bp,False)
        loss=cost-cashflow(b.stress,q,day,bp,True)
        g=cashflow(b.target,q,day,bp,True)-cost
        if cost<=cash and 0<loss<=risk and g>0 and g>=b.minimum*loss:
            answer=(q,loss,g)
    return answer

@lru_cache(None)
def brute(b,cash,risk,day,bp):
    # Above S+risk/100 a single gross lot already exceeds the budget.
    top=min(b.ceiling,b.target-1,b.stress+int(risk)//100,int(cash)//100)
    ok=[p for p in range(max(b.floor,b.stress)+1,top+1) if all_lots(p,b,cash,risk,day,bp)[0]]
    return max(ok,default=0)

def bounds(z,ratio,pc,f=1.):
    floor=lambda y:int(np.floor(y*100+1e-7))
    return Limits(floor(z.F*f),min(3000,int(pc*110+.5000001)-1),floor((z.L-z.A)*f),floor(z.H*f),ratio)

def check_limits(m,x,ind,orders,nav):
    refs=dict(zip(x.id,x.itertuples()))
    results=[]
    for r in ind[ind.base_ok & ind.variant.str.startswith('ind_N_')].itertuples():
        z=refs[r.id]
        ratio=int(r.variant.split('_')[-2])
        b=bounds(z,ratio,z.pc)
        day=m.d[r.D]
        args=b,CAPITAL,10000,day,r.bp
        q,loss,g=all_lots(tick(z.C),*args)
        top=brute(*args)
        assert top==highest(*args,100)
        assert bool(q)==r.D_approved and (not q or (q,loss,g,top)==(r.Dqty,r.D_loss,r.D_G,r.Dmax))
        results.append((r.variant,r.segment,r.id,top,q,loss,g))
    write(pd.DataFrame(results,columns='variant segment id cap qty loss G'.split()),m.out/'enumeration.parquet')
    caps=nav.set_index(['variant','segment','i']).nav
    summaries=[]
    for row in [orders,ind[ind.D_approved]]:
        for r in row.itertuples():
            if r.reason=='cut':
                continue
            z=refs[r.id]
            ratio=int(r.variant.split('_')[-2])
            c=CAPITAL if r.variant.startswith('ind_') else int(caps[r.variant,r.segment,r.D])
            risk=(c+50)//100
            b=bounds(z,ratio,z.pc)
            args=b,c,risk,m.d[r.D],r.bp
            assert all_lots(tick(z.C),*args)[0]==r.Dqty
            assert brute(*args)==r.Dmax
            if r.reason=='occupied':
                continue
            s,i=z.s,r.day
            pc=m.pc[s,i]
            f=pc/z.C
            bd=bounds(z,ratio,pc,f)
            args=bd,c,risk,m.d[i],r.bp
            mx=min(int(r.Dmax*f+1e-7),brute(*args))
            assert mx==r.pmax and r.budget==risk
            if not r.planned:
                continue
            assert r.G>0 and r.loss>0 and r.loss<=risk and z.F*f<r.P/100<z.H*f
            assert all_lots(int(r.P),*args)==(r.planned,r.loss,r.G)
            assert tick(m.bars[s,i][1,3])==r.P<=mx
            assert r.reserve==cashflow(r.P,r.planned,m.d[i],r.bp,False)<=c
            bar=m.bars[s,i][2]
            px=int(bar[0]*100+.5000001)
            fill=px<r.P or (px==r.P and r.variant.endswith('equal'))
            qty=min(r.planned,int(bar[4]*.01)//100*100) if fill else 0
            assert r.q==qty and (qty==0 or r.price==px)
            if px==r.P and not r.variant.endswith('equal'):
                assert r.reason=='equal' and not r.q
            one=all_lots(int(r.P)-1,*args)
            summaries.append(dict(variant=r.variant,segment=r.segment,id=r.id,E=m.d[i],limit_fen=r.P,qty=r.planned,
                                  first_fen=px,bar_volume=bar[4],minus_one_qty=one[0],minus_one_G=one[2],
                                  minus_one_strict=min(one[0],int(bar[4]*.01)//100*100) if px<r.P-1 else 0,
                                  G=r.G,loss=r.loss,reserved=r.reserve,reason=r.reason,source=m.source[s,i],QA=m.qa[s,i]))
    write(pd.DataFrame(summaries),m.out/'order_audit.csv')
    # Demonstrate the omitted-G trap on an actual observation.
    bad=ind.query("variant=='ind_N_0_strict' and segment=='review' and D_reason=='space' and base_ok")
    assert len(bad)>0
    for r in bad.itertuples():
        z=refs[r.id]
        b=bounds(z,None,z.pc)
        assert size(r.D_price,b,CAPITAL,10000,m.d[r.D],5,100)>0 and not r.D_approved
    return len(results),len(summaries)

def reconcile(m,summary,nav,ind,orders,fills,sales,rights):
    assert not len(rights), 'snapshot changed, need to post rights'
    checks=[]
    legs=collections.defaultdict(list)
    for r in sales.itertuples():
        legs[r.variant,r.segment,r.id].append(r)
    posted=collections.defaultdict(list)
    for t in (fills,ind[ind.q.gt(0)]):
        for r in t.itertuples():
            paid=cashflow(r.price,r.q,m.d[r.day],r.bp,False)
            assert paid==r.paid and r.div==0 and not r.unknown
            sold=received=qty=0
            ledger=posted[r.variant,r.segment]
            ledger.append((r.day,2,-paid,r.q,r.s))
            for leg in legs[r.variant,r.segment,r.id]:
                i=leg.i
                assert i>r.day and (i,leg.j)>(r.trigger,r.trigger_j)
                price=m.o[r.s,i] if leg.j==-1 else m.bars[r.s,i][leg.j,0]
                assert int(price*100+.5000001)==leg.price>leg.lower
                if leg.j!=-1:
                    assert leg.q<=int(.01*m.bars[r.s,i][leg.j,4])
                net=cashflow(leg.price,leg.q,m.d[i],r.bp,True)
                assert net==leg.net
                ledger.append((i,leg.j,net,-leg.q,r.s))
                sold+=leg.q*leg.price
                received+=net
                qty+=leg.q
            assert qty==r.q and received-paid==r.pnl
            assert r.fees==sold-received+paid-r.q*r.price
            assert r.day1+r.gap+r.later+r.div-r.fees==r.pnl
            checks.append((r.variant,r.segment,r.id,paid,received,r.pnl,r.fees,received-paid-r.pnl))
    write(pd.DataFrame(checks,columns='variant segment id cost received pnl fees error'.split()),m.out/'ledger.csv')
    by=summary.set_index(['variant','segment'])
    for key,g in nav.groupby(['variant','segment']):
        cash=CAPITAL
        q=0
        entries=collections.defaultdict(list)
        for i,j,amt,n,s in sorted(posted[key]):
            entries[i].append((amt,n,s))
        y=[cash]
        for row in g.itertuples():
            for amt,n,s in entries[row.i]:
                if n>0:
                    assert not q
                    symbol=s
                else:
                    assert q>=-n and symbol==s
                cash+=amt
                q+=n
                assert cash>=0
            value=int(m.c[symbol,row.i]*100+.5000001)*q if q else 0
            assert cash==row.cash and q==row.q and not row.frozen and not row.due
            assert value==row.px*q and cash+value==row.nav
            y.append(cash+value)
        a=by.loc[key]
        assert y[-1]-CAPITAL==a.net
        assert abs(max(1-np.array(y)/np.maximum.accumulate(y))-a.dd)<1e-12
    assert len(by)==nav.groupby(['variant','segment']).ngroups
    return len(checks),len(nav)
def time_tests(m,x,w):
    # Remove all future days, membership, bonus information and bars. Keep only historical valid indices.
    by_w=dict(zip(w.id,w.itertuples()))
    tested=0
    for z in x[x.base_ok].itertuples():
        i=z.D
        y=copy.copy(m)
        y.d=m.d[:i+1]
        y.n=i+1
        y.ix=m.ix.iloc[:i+1]
        y.valid={z.s:m.valid[z.s][m.valid[z.s]<=i]}
        y.bars={}
        y.snaps=m.snaps[m.snaps<m.d[z.W]]
        y.shares={z.s:[r for r in m.shares[z.s] if r[1]<m.d[i]]}
        y.bonus={}
        for k in ['o','h','l','c','pc','v','amt','trade','st','f','ok']:
            setattr(y,k,getattr(m,k)[:,:i+1])
        rebuilt=scan_w(y,by_w[z.id],i)[0]
        for key in ['D','K','peak','F','H','L','A']:
            assert rebuilt[key]==getattr(z,key)
        for key,v in raw(y,z).items():
            assert v==getattr(z,key) or (pd.isna(v) and pd.isna(getattr(z,key))),key
        assert y.cap(z.s,i)==m.cap(z.s,i)
        agent=Rebound(P,config('N',0,'strict'))
        a=plan(y,agent,z,CAPITAL)
        assert a==plan(m,agent,z,CAPITAL)
        if a['reason'] or i+1>=m.n:
            continue
        e=i+1
        y.bars={(z.s,e):m.bars[z.s,e][:2].copy()}
        y.d=m.d[:e+1]
        y.n=e+1
        y.shares={z.s:[r for r in m.shares[z.s] if r[1]<m.d[e]]}
        for k in ('st','pc','trade'):
            setattr(y,k,getattr(m,k)[:,:e+1])
        before=recheck(y,agent,z,a,CAPITAL)
        after=recheck(m,agent,z,a,CAPITAL)
        pd.testing.assert_series_equal(pd.Series(before),pd.Series(after))
        tested+=1
    for i in x[x.base_ok].D.to_numpy()[::13]:
        truncated=rank(x[x.D<=i].copy())
        cols=[k for k in x if k.startswith(('rank_','pass_','score_'))]
        pd.testing.assert_frame_equal(truncated[cols],x.loc[x.D<=i,cols])
    return tested

def regress(m,w,x,summary,orders,fills,ind):
    for k,df,cols in [('summary',summary,['segment','orders','n','net','dd','open']),
                      ('orders',orders,['segment','id','reason','planned','q','Dmax','pmax']),
                      ('fills',fills,['segment','id','q','price','paid','exit_day','exit_j','why','pnl','fees'])]:
        ref=old(k)
        for new,prev in [('M_E_1_strict','M_E'),('M_E_1_equal','M_E_equal'),('N_1_strict','M_line')]:
            filtered=lambda t,v:t[t.variant==v][cols].sort_values(cols[:2]).reset_index(drop=True)
            pd.testing.assert_frame_equal(filtered(df,new),filtered(ref,prev),check_dtype=False,check_exact=True)
    ref=old('ind')
    keys=['id','q','price','paid','trigger','trigger_j','exit_day','exit_j','pnl','fees','why']
    s=ind[(ind.variant=='ind_N_0_strict')&(ind.segment=='whole')&(ind.q>0)][keys].sort_values('id')
    b=ref[ref.variant.eq('M_SIMPLE')&ref.id.isin(s.id)][keys].sort_values('id')
    pd.testing.assert_frame_equal(s.reset_index(drop=True),b.reset_index(drop=True),check_dtype=False,check_exact=True)
    r=summary[(summary.variant=='M_E_1_strict')&(summary.segment=='review')].iloc[0]
    d=eligible(x,'review')
    a=[sum(w.segment=='review'),len(d),sum(d.bound),r.ind_D,r.orders,r.n]
    assert a==[29413,4407,308,3,2,0],a
    strict=orders[(orders.variant=='N_0_strict')&(orders.segment=='review')]
    conflict=strict[strict.reason=='occupied']
    assert len(conflict)>0
    for row in conflict.itertuples():
        prev=strict[(strict.day==row.day)&(strict.id==row.by)].iloc[0]
        assert prev.prior>row.prior and prev.confirmed==2 and prev.reason=='equal'
    return a,len(s),len(conflict)

def audit(m,w,x):
    read=lambda k:pd.read_parquet(m.out/(k+'.parquet'))
    summary,nav,ind,orders,fills,sales,rights=map(read,['summary','nav','ind','orders','fills','sales','rights'])
    a,b,c=regress(m,w,x,summary,orders,fills,ind)
    print('old',a,b,c,flush=True)
    tested=time_tests(m,x,w)
    sizes,order_count=check_limits(m,x,ind,orders,nav)
    trades,days=reconcile(m,summary,nav,ind,orders,fills,sales,rights)
    save(m.out/'audit.json',dict(old=a,strict_exits=b,simultaneous_conflicts=c,prefix_D=int(x.base_ok.sum()),
                                 prefix_E=tested,limits=sizes,orders=order_count,ledger=trades,daily_nav=days,
                                 error_fen=0,variants=summary.variant.nunique(),accounts=len(summary)))
    print('audit',trades,days,flush=True)
