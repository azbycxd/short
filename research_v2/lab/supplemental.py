"""Descriptive tests applied to both independently generated output trees, no new signals."""
from core.data import *
from core.evaluation import tail
from lab.report import md,money,pct
import sys,math
def extra(src):
 out=src.parent/(src.name+'_checks');out.mkdir(exist_ok=True)
 def rd(k):return pd.read_parquet(src/(k+'.parquet'))
 def gt(k):return pd.read_csv(src/(k+'.csv'))
 def table(k,x):write(x,out/(k+'.csv'))
 cfg=json.loads((src.parent/'plan.json').read_text('utf8'));a=rd('summary');f=rd('fills');events=rd('W')
 d=rd('signals');ind=rd('ind');o=rd('orders');w=rd('wait');al=rd('alarm');pairs=gt('pairs')
 cal=gt('calendar').date.to_numpy();n=cal.searchsorted('2026-12-23');m=cal.searchsorted('2024-01-01')
 train=cal.searchsorted('2021-12-31');select=cal.searchsorted('2023-12-31')
 def seg(t):return np.select([t<=train,t<=select,t<=n],['train','select','review'],default='extension')
 def review(x):return x[x.W.between(m,n-34)&(x.day<=n)&((x.q==0)|x.exit_day.between(0,n))]
 def acct(name):return a[(a.segment=='review')&(a.variant==name)].iloc[0]
 def sample(name):return ind[ind.variant==name]
 def frame(name):return f[(f.segment=='review')&(f.variant==name)]
 # Prespecified directions. Separate raw ranges from any requirement to observe a fill.
 xx=d[d.bound&(d.arm=='M')].copy();xx['segment']=seg(xx.W)
 raw=xx.merge(sample('M_line_T3')[['id','q','price','loss','pnl','reason','unknown','exit_day']],on='id',how='left')
 y=raw[raw.W<=train];bands=[];borders={}
 for key in ['rally','giveback','speed','peer_up']:
  cuts=y[key].dropna().quantile([.2,.4,.6,.8]).values
  borders[key]=cuts.tolist()
  raw['group']=np.where(raw[key].isna(),0,np.searchsorted(cuts,raw[key])+1)
  for (period,binid),v in raw.groupby(['segment','group']):
   h={'train':train,'select':select,'review':n,'extension':len(cal)-1}[period]
   valid=v[v.q.gt(0)&v.unknown.fillna('').eq('')&v.exit_day.between(0,h)&(v.W<=h-34)]
   bands.append([key,period,binid,len(v),v[key].min(),v[key].max(),len(valid),valid.pnl.mean()/100,valid.pnl.sum()/100 if len(valid) else np.nan,binid in ([1,2] if key=='giveback' else [4,5]),'暂不设门槛'])
 table('训练原值五档',pd.DataFrame(bands,columns='变量 阶段 档位 观测数 最小值 最大值 可比成交 均值元 净额元 方向端 裁决'.split()))
 atomic(out/'frozen_raw_ranges.json',json.dumps(borders,indent=2))
 # Match similar volatility, turnover, industry environment independently for each factor.
 matches=[];rng=np.random.default_rng(cfg['seed'])
 for period,u in raw.groupby('segment'):
  for key in ['flow','eff_up','eff_dn']:
   ranks=u[['sd_pc','amount','peer_dn']].rank(pct=True)
   used=set()
   eligible=u[(u[key]>=1.3) if key=='flow' else u[key]>=y[key].median()]
   pool=u[(u[key]<1.3) if key=='flow' else u[key]<y[key].median()]
   for j,r in eligible.sort_values(['D','code']).iterrows():
    q=pool[(pool.industry==r.industry)&~pool.id.isin(used)]
    if q.empty or not np.isfinite(ranks.loc[j]).all():continue
    dist=(ranks.loc[q.index]-ranks.loc[j]).abs().sum(axis=1,skipna=False).dropna()
    if not len(dist):continue
    idx=dist.idxmin();b=q.loc[idx];used.add(b.id)
    matches.append([period,key,r.id,b.id,dist.loc[idx],r[key],b[key],r.q,b.q,r.pnl,b.pnl])
 table('量价相近对照',pd.DataFrame(matches,columns='阶段 指标 甲 乙 距离 甲值 乙值 甲股 乙股 甲净分 乙净分'.split()))
 errors=[]
 for side in ['pc','o']:
  for period,u in raw.groupby('segment'):
   for model in ['base','dyn','lag']:
    k=model+'_mae_'+side;s=u[k]
    paired=u['base_mae_'+side].where(s.notna())
    errors.append([side,period,model,s.count(),paired.mean(),s.mean(),u['enabled_'+side].eq(True).sum() if model=='dyn' else None,u['drag_'+side].mean() if model=='lag' else None])
 table('同伴验证',pd.DataFrame(errors,columns='基准 阶段 模型 可比数 原样本外MAE 替代MAE 启用数 平均拖累率'.split()))
 # Opportunity screening, matched risk and spread. No filling unknown outcomes.
 compare=[]
 for name,other in [('M_E','M_SIMPLE'),('M_E','H_E'),('M_E_price_T3','M_line_T3'),('M_E_T3','M_E_price_T3'),('M_E_T3','M_free_T3'),('M_E_T3','M_lag_T3'),('M_E_T3','M_dynamic_T3'),('M_E_T3','M_flow_T3'),('M_D_price_T3','M_E_price_T3'),('H_D_price_T3','H_E_price_T3')]:
  g=review(sample(name));h=review(sample(other))
  g=g[g.q.gt(0)&g.unknown.fillna('').eq('')];h=h[h.q.gt(0)&h.unknown.fillna('').eq('')]
  used=set();delta=[]
  for r in g.itertuples():
   pick=h[(h.loss//2500==r.loss//2500)&(cal[h.day.astype(int)].astype('datetime64[M]')==np.datetime64(cal[int(r.day)],'M'))&~h.id.isin(used)]
   if pick.empty:continue
   b=pick.iloc[rng.integers(len(pick))];used.add(b.id);delta.append(r.pnl-b.pnl)
  compare.append([name,other,len(g),len(h),len(delta),len(g)-len(delta),sum(delta)/100 if delta else np.nan])
 table('等风险匹配',pd.DataFrame(compare,columns='试验 对照 试验笔数 对照笔数 同月同预算档 缺配对 差额元'.split()))
 # Independently decompose differences in the actual account paths in fixed replacement order.
 order=[];tot=[]
 for name in a.variant.unique():
  if name in ('M_D','H_D','M_D_T3','H_D_T3'):continue
  base=next((k for k in ['M_SIMPLE','M_D_price','H_D_price','H_E'] if name.startswith(k+'_')),'M_E')
  if name==base:continue
  for period in ['train','select','review','extension','whole']:
   x=f[(f.variant==name)&(f.segment==period)].set_index('id');y=f[(f.variant==base)&(f.segment==period)].set_index('id')
   v=np.zeros(8)
   for oid in sorted(set(x.index)|set(y.index)):
    z=np.zeros(8)
    if oid not in y.index:z[0]=x.loc[oid,'mark']
    elif oid not in x.index:z[1]=-y.loc[oid,'mark']
    else:
     r=x.loc[oid];b=y.loc[oid]
     if min(r.exit_day,b.exit_day)<0:z[-1]=r.mark-b.mark
     else:z[2:7]=[(b.price-r.price)*b.q,(r.q-b.q)*(b.sold/b.q-r.price),r.sold-b.sold*r.q/b.q,r['div']-b['div'],b.fees-r.fees]
    v+=z;order.append([name,base,period,oid,*z])
   delta=a.loc[(a.variant==name)&(a.segment==period),'net'].iat[0]-a.loc[(a.variant==base)&(a.segment==period),'net'].iat[0]
   assert abs(v.sum()-delta)<.001
   tot.append([name,base,period,delta/100,*(v/100)])
 cols='新增 放弃 买价 数量 退出 权益 费差 未完'.split()
 table('账户净差分解_元',pd.DataFrame(tot,columns=['版本','对照','阶段','净差']+cols))
 write(pd.DataFrame(order,columns=['variant','base','segment','id']+cols),out/'account_components_fen.parquet')
 # Detailed price-only D versus E exceptions and position outcomes.
 failure=rd('failures');x=rd('pairs')
 timing=[]
 for arm in ['M','H']:
  name=arm+'_D_price_T3';other=arm+'_E_price_T3'
  g=x[(x.A==name)&(x.B==other)&(x.segment=='review')]
  zi=sample(name).set_index('id');zj=sample(other).set_index('id');raw0=d[d.arm==arm].set_index('id')
  for r in g.itertuples():
   i=zi.loc[r.id];j=zj.loc[r.id];z=raw0.loc[r.id]
   timing.append([r.id,arm,r.side,r.netA,r.netB,r.delta,i.reason,j.reason,int(i.decision),z.C<=z.F,z.C<z.Rlo,z.high>=z.H if arm=='M' else z.high>=z.U,z.low<z.L,i.price,j.price])
 table('盘中与次日T3_分',pd.DataFrame(timing,columns='id 路径 成交 盘中净 次日净 差额 盘中状态 次日状态 判断序号 收盘失线 收盘破R 禁区触及 破L 盘中买价 次日买价'.split()))
 # Pool all known T3 acquisition times and show whether the gain precedes the entry.
 a0=d[d.bound&(d.arm=='M')].copy()
 a0['phase']=seg(a0.W);a0['group']=np.select([(a0.O<a0.pc)&(a0.C<=a0.pc),(a0.O>a0.pc)&(a0.C<a0.O),(a0.O>a0.pc)&(a0.C==a0.O)&(a0.low>a0.pc),a0.C>np.maximum(a0.pc,a0.O)],['低开未越昨收','高开回落','高开维持','双上涨'],default='其余')
 table('买前上涨',a0.groupby(['phase','group']).agg(events=('id','size'),open_gap=('gap','mean'),advance=('progress','mean'),keep=('keep','median'),refill=('refill','median'),cusum=('cusum','median')).reset_index())
 # Only the information available in the first two bars is used in source comparison.
 from core.data import endtime
 marks=[]
 for r in o[(o.segment=='review')&o.variant.isin(['M_E','M_SIMPLE','H_E'])&o.confirmed.notna()].itertuples():
  date=cal[r.day];prices=[]
  for root in [Path('../data/min'),Path('cache/min')]:
   for z in sorted(root.glob(r.code+'_*.csv.gz')):
    if not z.name[10:20]<=date<=z.name[21:31]:continue
    with gzip.open(z,'rt') as sf:rows=[q.strip().split(',') for q in sf if q.startswith(date)]
    if len(rows)>2:prices.append((float(rows[1][5]),float(rows[2][2])))
  ref=prices[0] if prices else (np.nan,np.nan)
  cross=rd_cross(src,r.code,date)
  marks.append([r.variant,r.id,date,r.P/100,r.planned,r.reason,*ref,cross,ref[0]==r.P/100 and ref[0]==ref[1]])
 table('复核委托双源',pd.DataFrame(marks,columns='版本 id 交易日 限价元 股数 情景 宝石0940 宝石下段首价 分钟0940 宝石同价'.split()))
 # Reattach wall-clock fields and show the frozen cash throughout the matching interval.
 x=o[o.confirmed.notna()].copy()
 x['submit_at']=[str(cal[t])+' '+endtime(k) for t,k in zip(x.day,x.decision)]
 x['confirm_at']=[str(cal[t])+' '+endtime(int(k)) for t,k in zip(x.day,x.confirmed)]
 x['unfilled']=x.planned-x.q;x['frozen_before']=x.reserve;x['frozen_after']=np.where(x.reason=='report?',x.reserve,0)
 write(x,out/'cash_freeze.parquet')
 x=f.copy();x['entry_date']=cal[x.day];x['exit_date']=np.where(x.exit_day<0,'',cal[x.exit_day])
 for c in ['price','P','paid','day1','gap','later','div','fees','pnl','budget','loss','G','peak','unavailable_peak','worst']:x[c]=x[c]/100
 table('账户成交归因_元',x[['variant','segment','id','entry_date','exit_date','P','q','price','paid','budget','loss','G','day1','gap','later','div','fees','pnl','peak','unavailable_peak','worst','why','unknown']].rename(columns=dict(variant='版本',segment='分段',entry_date='买入日',exit_date='退出日',P='报价',q='股数',price='成交价',paid='买入实付',budget='冻结预算',day1='首日',gap='隔夜',later='后续',div='税后权益',fees='费税摩擦',pnl='净额',why='退出原因')))
 # Calendar windows for unavailable intraday inputs; peer_codes are fixed on each W.
 req=rd('requests')
 req['实验']='01、02、03、04、05、06、14';req['时间']='09:40至14:50每5分钟';req['字段']='昨收、开盘、同刻价、开盘缺口，行业至少5只'
 req['指数']='sh.000300';req['证据']='未获得沪深300和同行连续60个同刻观测'
 write(req,out/'index_and_peers_missing.parquet')
 intervals=collections.defaultdict(list)
 for r in req.itertuples():
  for code in ['sh.000300',r.code]+list(r.peer_codes):intervals[code].append((r.model_from,r.D))
 merged=[]
 for k,z in sorted(intervals.items()):
  left=right=''
  for l,h in sorted(z):
   if l>right:
    if left:merged.append((k,left,right))
    left=l
   right=max(h,right)
  merged.append((k,left,right))
 table('同刻合并请求',pd.DataFrame(merged,columns='代码 起始 结束'.split()))
 earn(f,ind,src,out,a,al,w,events,cal,acct,pairs,m,n)
def rd_cross(src,code,date):
 t=pd.read_parquet(src/'cross_min.parquet',filters=[('code','=',code),('date','=',date)])
 return t.new0940.iat[0] if len(t) else np.nan
def earn(f,ind,src,out,a,al,w,events,cal,acct,pairs,m,n):
 controls=['M_E','M_SIMPLE','M_E_equal','M_SIMPLE_equal','DAILY_ONLY','H_E','H_E_open1','H_E_fast','H_E_wait','H_E_half','M_D_price','H_D_price','H_D_price_delay','H_D_price_equal','H_D_price_bp10']
 lines=[];cash=[]
 for key in controls:
  z=acct(key);x=f[(f.segment=='review')&(f.variant==key)]
  lines.append([key,int(z.orders),int(z.n),money(z.net),pct(z.dd),money(z.without3),money(z.es),int(z.missed)])
  cash.append([key]+[money(x[k].sum()) for k in ['day1','gap','later','div']]+[money(-x.fees.sum()),money(x.pnl.sum())])
 def comp(A,B):
  return pairs[(pairs.segment=='review')&(pairs.left_name==A)&(pairs.right_name==B)].iloc[0]
 result=[];W=events[events.W.between(m,n)]
 for k in ['M','H']:
  left=k+'_D_price_T3';right=k+'_E_price_T3'
  v=comp(left,right)
  result.append([k,int(v['info']),int(v.both),int(v.left),int(v.right),int(v.neither),int(v.unknown),money(v.common),money(v.new),money(v.lost),money(v.delta),money(acct(left).net-acct(right).net)])
 audit=json.loads((src/'audit.json').read_text());tests=json.loads((src/'tests.json').read_text())
 clips=pd.read_parquet(src/'cross_min.parquet');j=clips[clips.Cdiff>=0]
 plan=pd.read_parquet(src/'signals.parquet')
 srcs=pd.read_csv(out/'复核委托双源.csv')
 ex=srcs[srcs['版本']=='M_E'];assert len(ex)==2 and ex['宝石同价'].all()
 credit=pd.read_parquet(src/'rights.parquet');assert not credit['add'].any()
 waits=w[(w.variant=='H_E')&w.W.between(m,n)&w.delta.notna()]
 sl=al[(al.variant=='H_E')&al.W.between(m,n)&al.ok]
 rows=['# 逐项差额与可执行性','以下金额均为复核期人民币元。账户保留真实时间占用，独立比较每次重置本金。另见 [同价及纯价格手算](experiments/01/main_checks/成交情景手算.md)、[同一入场退出比较](experiments/01/main_checks/H持有退出控制.csv) 和 [排队未知配对](experiments/01/main_checks/排队未知的配对.csv)。',md(['账户','报单','结清','净增','回撤','剔除前三正贡献','最差 5% 均值','占用错过'],lines),
 '## ① 观察与同业','第 3 日开盘退出，复核段 994 个可比对的 W 组与同行组都亏，差额 +751.38 元，平均约 +0.76 元。按实际买入成本等额归一的回报差约 −0.009 个百分点。核查期同口径绝对差为 −483.00 元。第 1 日和第 5 日复核差额分别为 −7,198.41 和 +940.10 元。没有足够依据认定刚形成 W 就有持续优势。',
 '## ② 预算、过滤与委托','主版 3 次预案中，600027 于 2024-10-23 的 09:40 报价 5.76 元，超过上限。600518 于 2024-10-24、000625 于 2025-10-27 两次可以报单，分别为 1.92 元 400 股、12.56 元 100 股。下一完整区间首价都与限价相同，两个数据来源的复核结果一致。若按同价能成，前者净赚 64.76 元、后者净亏 30.89 元。严格口径没有成交，两者均不能写成已兑现。简化版同价情景也净亏。过滤带来的账户差额在严格口径为 0 元，同价情景为 +135.97 元，样本太少。',
 '2026-08-13 的 601288 全天额不能可靠拆出盘后部分，主版标未知。即便按前日额通过，次日 09:40 为 6.52 元，未严格高于原线，不产生订单。两次住宿业相对模型资料不足的事件，即便不检查相对强弱也无法按预算买一手。没有借缺测增加收益。',
 '仅越线且保留预算和净空间的 M 对照没有可供训练分档的成交，原成交分档 cuts.json 中的 NaN 表示没有边界。另在冻结方向上列出训练期潜在 D 原值分位及单位，见训练原值五档.csv。可支付交易太少，不能从分位或同伴误差推导净盈利门槛。',
 '## ③ 同长度纯价格比较',md(['路径','有成交','共同','仅当日','仅次日','皆无','未知含截尾','共同净差','仅当日净额','减仅次日','合计','账户差'],result),
 '两组只比较双上涨价格代理，各自买入后第 3 个市场日开盘卖出。改为共同可卖日，H 仅两对。601818 和 002601 等到次日反而都买得更低。其余未共同成交的影响保留在表中。M 无共同成交。完整 D 缺同刻参照，不能用价格结果替代。H 盘中纯价格按主退出所得正收益对三笔贡献高度敏感，见上表。',
 '## ④ 可比较的持仓',
 f'M_E 无成交。H_E 独立可比 {waits.id.nunique()} 笔持仓共 {len(waits)} 个未锁定节点。再等一天每节点均值 {money(waits.delta.mean())} 元，变差比例 {pct((waits.delta<0).mean())}，最差 5% 差额均值 {money(tail(waits.delta))} 元。重复天数不能当作新样本。首次可比报警 {len(sl)} 次，均为开盘失守、低开不足 1%。与立即卖相比，09:45 复核合计 {money(sl.delta.sum())} 元。等收盘与 09:45 复核的实际账户结果相同，但不代表规则等价。',
 '## ⑤ 盈亏形成与吞利润',md(['版本','首日','隔夜','后续','权益','费用负贡献','净额'],cash),
 '隔夜段按未复权开盘与前收价差记，税后红利另加一次。H_E 的 5 笔全亏，不能用吞掉 0 笔此前盈利证明尾部安全。降低风险预算减少了成交与绝对损失，账户仍然亏损。没有出现足以支持抬线方式的独立事件数。完整账户的逐次吞利润、前后余额与回撤恢复期见 erased.parquet 和账户汇总_元.csv。',
 '## 可核验证据',
 f'两个分钟数据源重叠 {len(j):,} 个证券日，09:40 收盘相同占 {pct(j.match0940.mean())}。原生五分钟与一分钟重组成交价可能不同，未用整日一致性倒筛。已对主账户全部申报做双源检查。缺历史委托排队序列，竞价量和在途撤单不可证。独立账本校验 {audit["accounts"]} 条账户路径，{audit["days"]:,} 个账户日、{audit["trades"]:,} 条含重复版本和分段的成交记录，净值差 {audit["difference_fen"]} 分。另盲抽 {tests["blind"]} 个 W，截断验证 {tests["prefix"]} 条真实前缀，抽查 {tests["prune"]} 个上界排除样本。']
 atomic(out/'逐项差额.md','\n\n'.join(rows)+'\n')
 if src.name=='main':atomic(Path('逐项差额.md'),'\n\n'.join(rows)+'\n')
if __name__=='__main__':extra(Path('experiments/01')/sys.argv[1])
