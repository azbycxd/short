"""Count removal of D constraints only. No candidate enters the simulator here."""
from source import *
from core.portfolio import size, Limits

def report(folder):
    x=pd.read_parquet(folder/'events.parquet')
    calendar=pd.read_csv(folder/'calendar.csv').date.to_numpy()
    # Before the merger, the legacy gate reports board before ST. Recover concurrent flags.
    prior=pd.read_parquet(Path(P['input'])/'market.parquet',columns=['code','i','isST'],
                          filters=[('i','<',int(calendar.searchsorted(P['exclude_sme_before'])))])
    st=x.gate.eq('ST').copy()
    sme=x.gate.eq('SME')
    flags=prior.set_index(['code','i']).isST.reindex(pd.MultiIndex.from_frame(x.loc[sme,['code','D']]))
    assert not flags.isna().any()
    st.loc[sme]=flags.to_numpy()!=0
    amount=x.amount.ge(P['min_signal_amount_cny'])
    known=x.D_date.lt(P['post'])
    cap=x.C*x.shares
    z=pd.DataFrame({
        '未收上M':x.C.le(x.F+1e-7),
        '当日已触H':x.high.ge(x.H-1e-7),
        '当日跌破L':x.low.lt(x.L-1e-7),
        '收盘失守R低点':x.C.lt(x.Rlo-1e-7),
        '历史板块不符':sme,
        '风险警示':st,
        '收盘超过30元':x.C.gt(P['max_price_cny']),
        '总市值未达200亿或未知':~cap.ge(P['min_total_cap_cny']),
        '成交额未达5亿或未知':~(amount&known),
        '收盘涨停':x.limit})
    # A rule is pivotal only if the event fails that rule and passes every other rule.
    counts=z.sum(axis=1)
    assert (counts.eq(0)==x.base_ok).all()
    groups={'结构四项':list(z)[:4],'股票池五项':list(z)[4:9],'流动性和市值':list(z)[7:9],
            '收盘与前高':list(z)[:2],'板块和风险警示':list(z)[4:6]}
    # Static affordability at D only, no simulation of relaxing any market eligibility rule.
    # For the price-only count the 30-yuan ceiling must not be tested twice.
    def budget_only(t):
        b=Limits(down(t.F),tick(t.C),down(t.L-t.A),down(t.H),0)
        return size(tick(t.C),b,1000000,10000,t.D_date,5,100)>0
    eligible=~z.iloc[:,:4].any(axis=1)&~x.limit
    can=pd.Series(False,index=x.index)
    can.loc[eligible]=[budget_only(t) for t in x[eligible].itertuples()]
    def row(label,cols):
        failed=z[cols].any(axis=1)
        other=z.drop(columns=cols).any(axis=1)
        budget=int((can&failed&~other).sum()) if set(cols).issubset(set(z.columns[4:9])) else None
        return [label,len(z),int(failed.sum()),int((failed&other).sum()),int((failed&~other).sum()),int((~other).sum()),budget]
    a=[row(k,[k]) for k in z]+[row(k,v) for k,v in groups.items()]
    table=pd.DataFrame(a,columns='限制 同期首越 单独检查不通过 同时违反其他项 只取消该项恢复 取消后通过 其中新增且过D预算与净空间'.split())
    lines=[]
    for j,k in enumerate(z):
        for b in list(z)[j+1:]:
            pair=z[k]&z[b]
            sole=pair&counts.eq(2)
            lines.append([k,b,int(pair.sum()),int(sole.sum()),row('',[k,b])[4]])
    joint=pd.DataFrame(lines,columns='限制一 限制二 同时违反 只违反这两项 同时取消恢复'.split())
    print(table.to_string(index=False))
    print(joint.nlargest(8,'同时违反').to_string(index=False))
    print(joint.nlargest(6,'只违反这两项').to_string(index=False))
    print(counts.value_counts().sort_index().to_dict())
    print('cap,amount unknown',cap.isna().sum(),(~known & amount).sum(),
          (cap.isna() & counts.eq(1)).sum(),(~known & amount & counts.eq(1)).sum())
    print('0-1-2+ constraints',counts.eq(0).sum(),counts.eq(1).sum(),counts.gt(1).sum())
    print('structure to pool',(~z.iloc[:,:4].any(axis=1)).sum(),(~z.iloc[:,:9].any(axis=1)).sum(),(~z.iloc[:,4:9].any(axis=1)).sum())
    print('after structure, not limit',z.loc[~z.iloc[:,:4].any(axis=1)&~z.iloc[:,-1]].sum().to_dict())
    print('lost R overlap', (z.iloc[:,3] & ~z.iloc[:,0]).sum())
    print('failed only cap and amount, clearing D budget and positive G',sum(can&z.iloc[:,7]&z.iloc[:,8]&counts.eq(2)))
    write(table,HERE/'限制影响.csv')
    write(joint,HERE/'限制重叠.csv')

if __name__=='__main__':
    report(HERE/'明细')
