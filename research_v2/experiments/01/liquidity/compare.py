"""Decision tables. All monetary fields in Chinese CSVs are yuan unless marked otherwise."""
from accounts import *
from core.data import endtime
from itertools import product

OUT=HERE/'明细'
OUT.mkdir(exist_ok=True)
SEG={'whole':'全期','train':'训练','select':'核查','review':'复核','extension':'补充'}
SC={'strict':'严格','equal':'同价可能成交'}
GROUP={'A':'A','B':'B','C':'C','D':'D','F':'双未过','X':'剔除双未过',
       'amt1':'成交额低','amt2':'成交额中','amt3':'成交额高','cap1':'市值低','cap2':'市值中','cap3':'市值高'}
SIG={'N':'无','A':'回落','B':'回升','C':'相对','AB':'回落+回升','AC':'回落+相对','BC':'回升+相对',
     'ABC':'联合','AND':'三组全强','PRE':'联合去当日相对'}
SIDES={'A':'回落','B':'回升','C':'相对'}
for weak,strong in PAIRS:SIG['off'+weak+strong]='关掉'+SIDES[strong]+'补'+SIDES[weak]
def read(k):
    path=WORK/('replay' if k in ['ind','signals'] else 'credited')
    return pd.read_parquet(path/(k+'.parquet'))
def export(rows,cols,file):
    table=pd.DataFrame(rows,columns=cols.split())
    write(table,OUT/(file+'.csv'))
    return table
def accounts(t):
    rows=[]
    for z in t.itertuples():
        rows.append((SEG[z.segment],SC[z.scenario],GROUP[z.group],SIG[z.rule],z.base,z.ind_D,z.ind_order,z.ind_fill,z.ind_n,z.ind_net/100,
                     z.D_count,z.orders,z.missed,z.filled,z.n,z.open,z.net/100,z.increment/100,z.nav/100,round(z.dd*100,4),z.wins,z.losses,
                     z.worst/100,z.severe,z.fees/100,z.biggest/100,round(z.top3_pct*100,2),z.without3/100,z.streak,
                     z.equal,z.touch,z.above,z.thin,z.partial,z.blocked,z.unknown_order,z.uncertain,z.mature,z.stocks,z.months))
    df=export(rows,'区间 撮合 池 过滤 基础事件 独立预案 独立可报 独立成交 独立结清 独立结清合计 账户预案 申报 冲突 成交 结清 未平 账户净额 较同池无过滤 期末权益 最大回撤百分比 盈利笔数 亏损笔数 最差一笔 亏达预算笔数 总成本 最佳一笔 前三占正贡献百分比 扣前三后 最长连亏 同价未成 首价高后来触及 首价高未触及 量少未成 部分成交 卖出受阻 订单缺口 持仓存疑 成熟独立笔数 证券数 月份','账户对照')
    write(df[df['过滤'].eq('无')&df['池'].isin(['A','B','C','D','双未过','剔除双未过'])],OUT/'无过滤账户.csv')
    write(df[df['池'].str.contains('成交额|市值')],OUT/'金额市值分档.csv')

def actuals(t,x,orders,fills):
    ref=x.set_index('id')
    rows=[]
    for z in fills.itertuples():
        group,rule,sc=z.variant.split('_')
        r=ref.loc[z.id]
        rows.append((SEG[z.segment],SC[sc],GROUP[group],SIG[rule],z.id,CAL[z.D],CAL[z.day],z.P/100,z.price/100,
                     z.q,z.paid/100,z.G/100,z.loss/100,z.budget/100,CAL[z.exit_day] if z.exit_day>=0 else '',z.why,
                     z.div/100,z.fees/100,z.pnl/100,z.mark/100,z.blocked,z.unknown,r.bucket,r.visible_y,r.cap_y,
                     r.giveback,r.decel,r.advance,r.retain,r.pre,r.current,r.score_A,r.score_B,r.score_C))
    export(rows,'区间 撮合 池 过滤 事件 D日 买入日 限价 成交价 股数 买入支出 净空间 压力损失 预算 卖出日 退出原因 权益分配 成本 净盈亏 含未结贡献 卖出阻塞次数 缺失 原门槛分层 可见额亿 市值亿 回吐比 减速 回升速度 突破保留 此前相对 当日相对 回落分位 回升分位 相对分位','账户逐笔')
    rows=[]
    for r in t[t.rule.eq('N')].itertuples():
        g=orders[(orders.variant==r.variant)&(orders.segment==r.segment)&orders.confirmed.notna()]
        ratio=g.planned/g.volume5*100
        rows.append((SEG[r.segment],SC[r.scenario],GROUP[r.group],r.orders,r.filled,r.equal,r.above,r.touch,r.thin,r.partial,r.blocked,
                     r.missed,r.halt,r.unknown_order,r.uncertain,r.severe,r.worst/100,r.es/100,
                     ratio.median() if len(g) else None,ratio.max() if len(g) else None,
                     int((g['first']*100-g.P).abs().lt(.01).sum()),int(g.flag.ne('OK').sum())))
    export(rows,'区间 撮合 池 申报 成交 排队未计 贵且未触 贵后触及 量不足 部分成交 退出受阻 资金冲突 停牌 复核成交缺失 持仓缺失 亏达预算 最差一笔 最差百分之五均值 申报占区间量百分比中位 申报占区间量百分比最大 同价单数 全日四价差异','执行风险')

def contrast(t,fills,orders,x):
    bucket=x.set_index('id').bucket.to_dict()
    ledger={(seg,k):g.set_index('id').mark.to_dict() for (seg,k),g in fills.groupby(['segment','variant'])}
    rows=[]
    for (seg,sc),a in t.groupby(['segment','scenario']):
        u=a.set_index(['group','rule'])
        tests=[(key,'N',base,'N') for key,base in [('B','A'),('C','A'),('D','A'),('D','B'),('D','C'),('D','X')]]
        tests += [('D','ABC','D','off'+pair) for pair in PAIRS]+[('D','ABC','D','N')]
        for key,rule,base,off in tests:
            on=u.loc[key,rule]
            ref=u.loc[base,off]
            hi=ledger.get((seg,on.variant),{})
            lo=ledger.get((seg,ref.variant),{})
            gain=hi.keys()-lo.keys()
            missing=lo.keys()-hi.keys()
            common=hi.keys()&lo.keys()
            added=sum(hi[i] for i in gain)
            displaced=sum(lo[i] for i in missing)
            change=sum(hi[i]-lo[i] for i in common)
            assert added-displaced+change==on.net-ref.net
            busy=orders.loc[(orders.segment==seg)&(orders.variant==on.variant)&orders.reason.eq('occupied'),'id']
            rows.append((SEG[seg],SC[sc],GROUP[key],SIG[rule],GROUP[base],SIG[off],on.net/100,ref.net/100,
                         (on.net-ref.net)/100,(on.dd-ref.dd)*100,len(gain),added/100,sum(hi[i]<0 for i in gain),
                         sum(min(0,hi[i]) for i in gain)/100,len(missing),displaced/100,len(set(busy)&missing),
                         change/100,sum(hi[i] for i in hi if bucket[i]=='neither')/100,
                         '|'.join(sorted(gain)),'|'.join(sorted(missing))))
    export(rows,'区间 撮合 方案池 方案 参照池 参照 方案净额 参照净额 实际增量 回撤变化百分点 新增笔数 新增净额 新增亏损笔数 新增亏损额 放弃笔数 放弃原净额 其中因占用错过 共同成交差额 方案内双未过贡献 新增清单 放弃清单','账户增量')

def diagnostics(ind,x):
    d=ind[ind.variant.eq('D')&ind.D_approved].merge(
        x[['id','code','D_date','E_date','giveback','advance','decel','retain','pre','current','joint','symbol_new','pass_ABC']+
          SCORES+['except_'+k for k in PAIRS]],on=['id','code'])
    write(d[(d.segment=='whole')&d.bucket.eq('neither')],OUT/'886独立机会_分.csv')
    rows=[]
    for (seg,sc),g in d.groupby(['segment','scenario']):
        for group in ['A','B','C','joint']:
            sk='score_'+group if group!='joint' else group
            for band,b in g.groupby(pd.cut(g[sk],[-.01,1/3,2/3,1],labels=['低','中','高']).astype('str').fillna('未知')):
                a=b[b.pnl.notna() & b.unknown.fillna('').eq('')]
                r=a.pnl/100
                rows.append((SEG[seg],SC[sc],SIDES.get(group,'联合'),band,len(b),b.submitted.sum(),len(a),a.code.nunique(),
                             r.sum(),r.mean(),r.median(),(r>0).sum(),r.min(),int((a.pnl<=-a.budget).sum())))
    export(rows,'区间 撮合 组 强度 预案 可报 已结清可核 股票数 合计 均值 中位数 盈利笔数 最差 亏达预算','独立强度')
    match(d)
    for frame,key in [(x,'信号连续值'),(ind,'独立回放')]:
        write(frame,OUT/(key+'.parquet'))

def match(d):
    # Within-stratum matches use the training median of each control.
    train=d[(d.segment=='train')&(d.scenario=='strict')&d.submitted]
    med=train[['G','loss']+SCORES].median()
    out=[]
    for (seg,sc),g in d[~d.segment.isin(['extension','whole'])].groupby(['segment','scenario']):
        closed=g[g.pnl.notna()&g.mature&g.unknown.fillna('').eq('')].dropna(subset=SCORES)
        for pair in PAIRS:
            weak,donor=['score_'+i for i in pair]
            other=next(k for k in SCORES if k not in (weak,donor))
            strata=sum(2**i*closed[k].gt(med[k]).astype(int) for i,k in enumerate(['G','loss',other]))
            b=closed.assign(strata=strata)
            for field,axis,criterion in [(donor,weak,'互补'),(weak,donor,'弱项损害')]:
                for low in [True,False]:
                    h=b[b[axis].lt(.5).eq(low)]
                    a1=h[h[field]>.5]
                    a0=h[h[field]<=.5]
                    pairs=[]
                    for _,a in a1.iterrows():
                        for _,c in a0[a0.strata.eq(a.strata)].iterrows():
                            pairs.append((abs(a[axis]-c[axis]),a.id,c.id,(a.pnl-c.pnl)/100))
                    seen=set()
                    diffs=[]
                    for _,high,bottom,gain in sorted(pairs):
                        if high not in seen and bottom not in seen:
                            diffs.append(gain)
                            seen.update([high,bottom])
                    out.append((SEG[seg],SC[sc],SIDES[pair[0]],SIDES[pair[1]],criterion,SIDES[axis[-1]]+('弱' if low else '不弱'),
                                len(a1),len(a0),len(diffs),np.mean(diffs) if diffs else None,np.median(diffs) if diffs else None))
    export(out,'区间 撮合 原弱项 补偿项 核查 分组 偏强数 非强数 匹配对数 偏强减非强均值 偏强减非强中位数','互补配对')

def main():
    t=pd.read_csv(WORK/'credited/summary.csv')
    x,ind,orders,fills=map(read,['signals','ind','orders','fills'])
    accounts(t)
    actuals(t,x,orders,fills)
    contrast(t,fills,orders,x)
    diagnostics(ind,x)
    for k in ('orders','nav','plans','sales','rights','fills'):
        write(read(k),OUT/(k+'.parquet'))
    for k in ('cuts.json','locked.json'):
        (OUT/k).write_bytes((WORK/k).read_bytes())
    # Same rules, same reference account. Do not rerun the former experiment.
    prior=pd.read_csv(PREV/'明细/accounts.csv')
    for z in t[(t.group=='A') & t.rule.eq('N')].itertuples():
        ref=prior[(prior.variant=='N_0_'+z.scenario) & prior.segment.eq(z.segment)].iloc[0]
        assert (z.net,z.n,z.orders)==(ref.net,ref.n,ref.orders)
    print('A matches the prior account. Reports in',OUT)
if __name__=='__main__':main()
