"""Read the new ledgers only. Annual profits are differences of consecutive year-end equity."""
from run import WORK,HERE,NAMES,MODE,CAPITAL,LQ,pd,np,write

def read(k):return pd.read_parquet(WORK/(k+'.parquet'))
def export(table,name):
    write(pd.DataFrame(table).round(4),HERE/(name+'.csv'))

def main():
    cal=pd.read_csv(LQ/'work/calendar.csv').date.to_numpy()
    runs=pd.read_csv(WORK/'summary.csv').set_index('variant')
    nav=read('nav')
    fills=read('fills')
    signals=read('candidates').set_index('id')
    daily={k:g.sort_values('i') for k,g in nav.groupby('name')}
    ledger={k:{r.id:r for r in g.itertuples()} for k,g in fills.groupby('variant')}
    assert nav.due.max()==0
    summaries,ann,detail=[],[],[]
    for mode,caption in MODE.items():
        for j,title in NAMES.items():
            normal=f'{j}_{mode}_0'
            stress=f'{j}_{mode}_1'
            a,b=runs.loc[normal],runs.loc[stress]
            left,right=ledger[normal],ledger[stress]
            skipped=b.skipped.split('|')
            assert not set(skipped)&right.keys()
            assert sum(left[k].pnl for k in skipped)==a.top2
            header=dict(撮合=caption,账户=j,规则=title)
            changes=[]
            start=CAPITAL
            other_start=CAPITAL
            dn,ds=daily[normal],daily[stress]
            assert np.array_equal(dn.i,ds.i)
            years=cal[dn.i].astype('U4')
            for yr in np.unique(years):
                current=dn.loc[years==yr]
                alt=ds.loc[years==yr]
                end=int(current.nav.iat[-1])
                other_end=int(alt.nav.iat[-1])
                changes.append(end-start)
                count=lambda items:sum(cal[p.day][:4]==yr for p in items.values())
                ann.append(dict(**header,年度=yr,买入笔数=count(left),持仓收盘日数=int(current.q.gt(0).sum()),
                                年初权益元=start/100,年末权益元=end/100,年净利润元=(end-start)/100,
                                跳过两笔后买入笔数=count(right),跳过两笔后年净利润元=(other_end-other_start)/100))
                start,other_start=end,other_end
            assert sum(changes)==a.net and other_start-CAPITAL==b.net
            summaries.append(dict(**header,候选=a.candidates,申报=a.orders,资金冲突=a.missed,成交=a.n,年均笔数=a.n/len(changes),
                盈利年数=sum(v>0 for v in changes),亏损年数=sum(v<0 for v in changes),持平年数=changes.count(0),
                净利润元=a.net/100,较原BC元=(a.net-runs.loc[f'1_{mode}_0','net'])/100,最大回撤百分比=100*a.dd,
                最差单笔元=a.worst/100,盈利笔数=a.wins,费用摩擦元=a.fees/100,持仓收盘日数=a.occupied,
                日均仓位百分比=100*a.deploy,累计买入支出元=a.invested/100,每万元买入支出净赚元=10000*a.net/a.invested,
                最大两笔盈利元=a.top2/100,占全部正利润百分比=100*a.top2/a.pos,第一笔事件=skipped[0],第二笔事件=skipped[1],
                跳过后成交=b.n,跳过后净利润元=b.net/100,跳过后最大回撤百分比=100*b.dd,
                跳过后新增笔数=len(right.keys()-left.keys()),跳过后另未买笔数=len(left.keys()-right.keys())-2,
                后续交易变动贡献元=(b.net-a.net+a.top2)/100))
            for oid in sorted(left.keys()|right.keys(),key=lambda oid:(signals.loc[oid,'D'],oid)):
                z=signals.loc[oid]
                rank=skipped.index(oid)+1 if oid in skipped else None
                role='跳过第'+str(rank)+'大盈利' if rank else ('共同成交' if oid in left and oid in right else '重放新增' if oid in right else '重放未买')
                item=dict(**header,观察号=oid,信号日=z.D_date,买入日=z.E_date,信号分类=NAMES.get(z.kind,'边界或缺项'),
                          回升分位=z.score_B,相对分位=z.score_C,重放对照=role)
                for prefix,rows in [('',left),('重放',right)]:
                    if oid not in rows:continue
                    p=rows[oid]
                    item.update({prefix+k:v for k,v in dict(限价元=p.P/100,成交价元=p.price/100,股数=p.q,买入支出元=p.paid/100,
                        卖出日=cal[p.exit_day],退出原因=p.why,卖出毛额元=p.sold/100,分红净额元=p.div/100,费用摩擦元=p.fees/100,
                        净利润元=p.pnl/100).items()})
                item['重放减正常元']=((right[oid].pnl if oid in right else 0)-(left[oid].pnl if oid in left else 0))/100
                detail.append(item)
    export(summaries,'账户对照')
    export(ann,'逐年盈亏')
    export(detail,'逐笔明细')
    print(pd.DataFrame(summaries)[['撮合','账户','成交','净利润元','较原BC元','最大回撤百分比','日均仓位百分比','每万元买入支出净赚元',
        '占全部正利润百分比','跳过后净利润元','盈利年数','亏损年数']].round(2).to_string(index=False))

if __name__=='__main__':main()
