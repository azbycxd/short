"""Attribute paired account changes by event. Fixed-capital quotes are price diagnostics only."""
from run import HERE,PREV,OUT,CAL,np,pd,sell,write
import math
SEG={'train':'训练','select':'核查','review':'复核','extension':'补充','whole':'全期'}
SC={'strict':'严格','equal':'同价可能成交'}
SIDE={'1':'①回升强、相对弱','2':'②相对强、回升弱','0':'其他BC'}
TEST={'A':'原BC','B':'仅当前正','C':'当前正且改善正','D25':'当前正且改善≥P25','D50':'当前正且改善≥P50','D75':'当前正且改善≥P75'}
def read(k):return pd.read_parquet(OUT/(k+'.parquet'))
def ratio(num,den):
    return num/den if pd.notna(den) and den>0 else np.nan
def point(v):
    return v/100 if pd.notna(v) else np.nan
def export(records,name):
    pd.DataFrame(records).round(7).to_csv(HERE/(name+'.csv'),index=False,encoding='utf-8-sig',float_format='%.7g')
def label(s):
    if s=='A':return '共同基准',s,TEST[s]
    return SIDE[s[0]],s[1:],TEST[s[1:]]
def price(z,p):
    filled=p.q>0
    check=p.planned>0
    quoted=point(p.P) if check else np.nan
    price=point(p.price) if filled else np.nan
    dclose=z.C*p.F/z.F if check else np.nan
    gain=sell(int(p.J),int(p.q),CAL[p.day],5)-p.paid if filled else np.nan
    return dict(D收盘=z.C,D时M=z.F,D时H=z.H,D位置百分比=100*(z.C-z.F)/(z.H-z.F),
                E时M=p.F,E时H=p.H,最高报价=point(p.pmax),拟报价格=quoted,计划股数=p.planned,
                报价位置百分比=100*ratio(quoted-p.F,p.H-p.F),较D收盘报价变化百分比=100*(ratio(quoted,dclose)-1),
                计划G元=point(p.G),压力损失元=point(p.loss),计划盈亏比=ratio(p.G,p.loss),
                成交价=price,实际股数=p.q,买入总支出元=point(p.paid) if filled else np.nan,
                买入位置百分比=100*ratio(price-p.F,p.H-p.F),买入后到H净空间元=point(gain),
                实际净利除以计划风险=ratio(p.pnl,p.loss),退出日=CAL[int(p.exit_day)] if filled and p.exit_day>=0 else '',
                退出原因=p.why if filled else '',全部成本元=point(p.fees),净损益元=point(p.pnl))
def context(z):
    target=z.side!='0'
    return dict(观察号=z.id,信号日=z.D_date,复核日=z.E_date,事件方向=SIDE[z.side],
                回升分位=z.score_B,相对分位=z.score_C,弱项速度=z.speed if target else np.nan,
                弱项改善=z.change if target else np.nan,当时分档=z.band)
def account_tables(x):
    tab=pd.read_csv(OUT/'summary.csv')
    fill=read('fills')
    frames={(seg,v):dict(zip(g.id,g.itertuples())) for (seg,v),g in fill.groupby(['segment','variant'])}
    summary=[]
    trades=[]
    for r in tab.itertuples():
        direction,code,title=label(r.label)
        key=dict(区间=SEG[r.segment],撮合=SC[r.scenario],改变方向=direction,方案=code,要求=title)
        base=frames.get((r.segment,'A_'+r.scenario),{})
        v=frames.get((r.segment,r.variant),{})
        missing=base.keys()-v.keys()
        new=v.keys()-base.keys()
        shared=v.keys()&base.keys()
        avoided=-sum(min(base[k].mark,0) for k in missing)
        missed=sum(max(base[k].mark,0) for k in missing)
        added=sum(v[k].mark for k in new)
        common=sum(v[k].mark-base[k].mark for k in shared)
        assert avoided-missed+added+common==r.inc
        closed=[z for z in v.values() if z.exit_day>=0]
        win=sorted([z.pnl for z in closed if z.pnl>0],reverse=True)
        neg=[z.pnl for z in closed if z.pnl<0]
        avg1=np.mean(win) if win else np.nan
        avg2=np.mean(neg) if neg else np.nan
        summary.append(dict(**key,预案=r.D_count,申报=r.orders,资金冲突=r.missed,同价未计=r.equal,成交=r.filled,
            结清=r.n,未结=r.open,净利润元=r.net/100,相对原BC元=r.inc/100,最大回撤百分比=r.dd*100,最差单笔元=point(r.worst),
            盈利笔数=len(win),亏损笔数=len(neg),盈利均额元=avg1/100,亏损均额元=avg2/100,实际盈亏比=ratio(avg1,-avg2),
            计划盈亏比中位数=np.median([z.G/z.loss for z in v.values()]) if v else np.nan,
            避开亏损元=avoided/100,错过盈利元=missed/100,放弃笔数=len(missing),新增笔数=len(new),新增净贡献元=added/100,
            共同成交变动元=common/100,最大盈利元=win[0]/100 if win else np.nan,账面扣最大盈利后元=(r.net-sum(win[:1]))/100,
            账面扣前三后元=r.without3/100,前三占盈利百分比=100*ratio(sum(win[:3]),sum(win)),期末权益元=r.nav/100))
        for oid in sorted(base.keys()|v.keys(),key=lambda oid:(x[oid].D,oid)):
            old=base.get(oid)
            now=v.get(oid)
            if r.label=='A':kind='基准'
            elif not now:kind='放弃'
            elif not old:kind='新增'
            else:kind='共同'
            p=now or old
            prev=old.mark if old else 0
            value=now.mark if now else 0
            trades.append(dict(**key,**context(x[oid]),对照关系=kind,展示成交来源='本账户' if now else '原BC',
                本账户贡献元=value/100,原BC贡献元=prev/100,贡献差元=(value-prev)/100,
                原账户股数=old.q if old else 0,本账户股数=now.q if now else 0,
                **price(x[oid],p),卖出受阻次数=p.blocked,分红净额元=p.div/100))
    export(summary,'核心账户对照')
    export(trades,'账户逐笔')
def price_table(x):
    # Include every targeted BC event, even untradeable D or E, in each scenario.
    ind=pd.read_parquet(PREV/'独立回放.parquet')
    ind=ind[ind.segment.eq('whole')&ind.variant.eq('D')]
    rows=[]
    for p in ind.itertuples():
        if p.id not in x or x[p.id].side=='0':continue
        z=x[p.id]
        k='rel' if z.side=='1' else 'move'
        rows.append(dict(**context(z),撮合=SC[p.scenario],归属=SEG[z.segment],段内已发生=z.in_period,
            弱项单位='百分点' if k=='rel' else 'ATR',原ATR=z.A,回升段有效日数=z.rise_days,
            前二日=z.date2,前一日=z.date1,前二日速度=getattr(z,k+'2'),前一日速度=getattr(z,k+'1'),
            此前两日速度均值=getattr(z,k+'_avg'),回升速度=z.move0,相对速度=z.rel0,有效同行数=z.n0,
            此前正改善数=z.history,当时P25=z.q25,当时P50=z.q50,当时P75=z.q75,
            通过B=z.B_pass,通过C=z.C_pass,通过D25=z.D25_pass,通过D50=z.D50_pass,通过D75=z.D75_pass,
            D预案=p.D_approved,E可报=p.submitted,结果=p.reason,**price(z,p)))
    assert len(rows)==2*sum(z.side!='0' for z in x.values())
    export(rows,'弱项与价格逐笔')
if __name__=='__main__':
    signals=read('signals')
    x={z.id:z for z in signals[signals.pass_BC].itertuples()}
    account_tables(x)
    price_table(x)
