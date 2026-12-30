from replay import *

def tables(out):
    read=lambda k:pd.read_parquet(out/(k+'.parquet'))
    x,w,tab,ind,orders,fills,nav,paths=map(read,['signals','observations','summary','ind','orders','fills','nav','paths'])
    periods_table(tab,nav,out)
    funnels(x,w,tab,ind,orders,out)
    matched(x,ind,paths,out)
    exceptions(x,tab,ind,orders,fills,out)
    cases(x,ind,orders,paths,out)

def periods_table(tab,nav,out):
    days=pd.read_csv(out/'calendar.csv').date.to_numpy()
    full=nav[nav.segment.eq('whole')].copy()
    full['year']=pd.Series(days[full.i],index=full.index).str[:4]
    years=[]
    for name,block in full.groupby('variant'):
        cash=CAPITAL
        for year,g in block.groupby('year'):
            y=np.r_[cash,g.nav.to_numpy()]
            years.append(dict(variant=name,year=year,start=cash,end=y[-1],net=y[-1]-cash,dd=max(1-y/np.maximum.accumulate(y))))
            cash=y[-1]
    write(pd.DataFrame(years),out/'annual.csv')
    write(tab,out/'accounts.csv')

def funnels(x,w,tab,ind,orders,out):
    result=[]
    for seg in SEGS:
        a=eligible(x,seg)
        for name in ['N_0_strict','N_1_strict','M_E_1_strict']:
            t=tab[(tab.variant==name)&(tab.segment==seg)].iloc[0]
            r=ind[(ind.variant=='ind_'+name)&(ind.segment==seg)]
            f=r[r.base_ok]
            o=orders[(orders.variant==name)&(orders.segment==seg)]
            g=dict(segment=seg,variant=name,W=len(w) if seg=='whole' else sum(w.segment==seg),M=len(a),
                   bound=sum(a.bound),pool=sum(a.pool.eq('')),pool_in_bound=sum(a.pool.eq('')&a.bound),
                   structure=sum(a.structure.eq('')),both=sum(a.structure.eq('')&a.pool.eq('')),
                   limit_at_D=sum(a.structure.eq('')&a.pool.eq('')&a.limit),base=sum(a.base_ok),
                   unresolved=sum(a.structure.eq('')&~a.limit&a.pool.str.endswith('?')),
                   one_lot=sum(f.can_lot),budget_rejected=sum(~f.can_lot),space_rejected=sum(f.D_reason=='space'),
                   ind_D=t.ind_D,ind_submit=t.ind_submit,ind_fill=t.ind_fill,ind_closed=t.ind_n,
                   account_D=len(o),orders=t.orders,conflict=t.missed,filled=t.filled,closed=t.n,open=t.open,net=t.net)
            for reason in ['lost_line','expensive','touch_H','break_L','equal','touch','above','minutes?','report?','thin']:
                g['account_'+reason]=sum(o.reason==reason)
                g['ind_'+reason]=sum(f.D_approved & f.reason.eq(reason))
            result.append(g)
    write(pd.DataFrame(result),out/'funnel.csv')
    z=x.merge(ind[ind.variant.eq('ind_N_0_strict')&~ind.segment.eq('whole')][
        ['id','D_reason','Dmax','Dqty','loss100','G100','D_loss','D_G','pmax','check','P','planned','G','loss','reason','q','pnl']],how='left',on='id')
    z['first_rejection']=np.select([~z.in_period,z.structure.ne(''),z.pool.ne(''),z.limit],
                                   ['cut',z.structure.to_numpy(str),z.pool.to_numpy(str),'limit_up'],default=z.reason.fillna('none').to_numpy(str))
    write(z,out/'events.parquet')
    write(z[z.base_ok|((z.pool=='amount?')&z.structure.eq('')&~z.limit)],out/'candidates.csv')
    write(z.groupby(['segment','first_rejection'],dropna=False).size().reset_index(name='count'),out/'reasons.csv')

def matched(x,ind,paths,out):
    d=ind[ind.variant.eq('ind_N_0_strict') & ind.submitted & ~ind.segment.eq('whole')].merge(
        x[['id','score_A','score_B','score_C','D_date']],on='id').merge(paths[['id','r3']],on='id',how='left')
    tr=d[d.segment=='train']
    cuts={k:tr[k].median() for k in ['G','loss','score_A','score_B','score_C']}
    save(out/'training_medians.json',cuts)
    totals=[]
    pairs=[]
    for seg in SEGS[:-1]:
        f=d[d.segment==seg]
        for pair in PAIRS:
            weak,strong=['score_'+k for k in pair]
            third='score_'+next(iter(set('ABC')-set(pair)))
            for mode,data,target in [('closed',f[(f.q>0)&f.mature&f.pnl.notna()&f.unknown.eq('')],'pnl'),
                                     ('price_only',f[f.r3.notna()],'r3')]:
                eligible=data.dropna(subset=[weak,strong,third,'G','loss']).copy()
                eligible['stratum']=sum((eligible[k]>cuts[k]).astype(int)*(2**i) for i,k in enumerate([third,'G','loss']))
                for direction in ['weak','not_weak','harm_low','harm_high']:
                    # Average donor difference within each weakness class; reverse roles to test harm.
                    if direction in ('weak','not_weak'):
                        pool=eligible[eligible[weak].lt(.5)==(direction=='weak')]
                        treatment,near=strong,weak
                    else:
                        pool=eligible[eligible[strong].gt(.5)==(direction=='harm_high')]
                        treatment,near=weak,strong
                    high=pool[pool[treatment]>.5]
                    low=pool[pool[treatment]<=.5]
                    diff=[]
                    used=set()
                    possibilities=sorted((abs(a[near]-b[near]),a.id,b.id,a[target],b[target]) for _,a in high.iterrows()
                                         for _,b in low.iterrows() if a.stratum==b.stratum)
                    for distance,a,b,ya,yb in possibilities:
                        if a in used or b in used:
                            continue
                        used.update([a,b])
                        diff.append(ya-yb)
                        pairs.append((seg,pair,mode,direction,a,b,distance,ya,yb,ya-yb))
                    totals.append((seg,pair,mode,direction,len(data),len(pool),len(high),len(low),len(diff),np.mean(diff) if diff else None))
    write(pd.DataFrame(totals,columns='segment pair mode test n eligible high low pairs mean_difference'.split()),out/'matching.csv')
    write(pd.DataFrame(pairs,columns='segment pair mode test high_id low_id distance high low difference'.split()),out/'matched_pairs.csv')
def exceptions(x,tab,ind,orders,fills,out):
    results=[]
    for (seg,sc,ratio),block in tab.groupby(['segment','scenario','ratio']):
        t=block.set_index('rule')
        y=eligible(x,seg)
        b=t.loc['ABC']
        base=ind[(ind.variant==f'ind_N_{ratio}_{sc}')&(ind.segment==seg)]
        def ledger(v):
            z=fills[(fills.variant==v)&(fills.segment==seg)]
            return z.set_index('id').pnl.to_dict()
        active=ledger(b.variant)
        for pair in PAIRS:
            z=t.loc['off'+pair]
            skipped=ledger(z.variant)
            add=sorted(active.keys()-skipped.keys())
            lost=sorted(skipped.keys()-active.keys())
            shared=sorted(active.keys() & skipped.keys())
            diff=sum(active[i] for i in add)-sum(skipped[i] for i in lost)+sum(active[i]-skipped[i] for i in shared)
            assert diff==b.net-z.net
            exc=y[y['except_'+pair] & y.base_ok]
            r=base[base.id.isin(exc.id)]
            blocked=orders[(orders.variant==b.variant)&(orders.segment==seg)&(orders.reason=='occupied')]
            missed=sorted(set(lost)&set(blocked.id))
            results.append(dict(segment=seg,scenario=sc,ratio=ratio,pair=pair,base=len(exc),plans=int(r.D_approved.sum()),
                                released_ids='|'.join(r.loc[r.D_approved,'id']),ind_submit=int(r.submitted.sum()),on_orders=b.orders,
                                off_orders=z.orders,on_net=b.net,off_net=z.net,delta=diff,dd_on=b.dd,dd_off=z.dd,dd_change=b.dd-z.dd,
                                bought='|'.join(add),new_loss_n=sum(active[i]<0 for i in add),
                                new_loss=sum(min(0,active[i]) for i in add),lost='|'.join(lost),missed_busy='|'.join(missed),
                                common_delta=sum(active[i]-skipped[i] for i in shared)))
    write(pd.DataFrame(results),out/'exceptions.csv')

def cases(x,ind,orders,paths,out):
    y=ind[(ind.variant=='ind_N_0_strict')&(ind.segment=='review')&ind.base_ok].sort_values(['D','code'])
    ids=[]
    for condition in [y.submitted,y.D_approved&y.reason.isin(['expensive','lost_line']),y.can_lot&y.D_reason.eq('space')]:
        if condition.any():
            ids.append(y[condition].id.iloc[0])
    chosen=y.set_index('id').loc[ids].reset_index()
    z=chosen.merge(x[['id','D_date','C','O','F','L','H','A','giveback','advance','current','score_A','score_B','score_C','pass_ABC']],
                   on='id',suffixes=('_E','')).merge(paths[['id','E_date','at0940','first','r3']],on='id')
    write(z,out/'cases.csv')
