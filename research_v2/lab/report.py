"""Deterministic reporting, completely separate from the trading decisions."""
from core.data import pd,np,atomic,write,Path,json
from core.evaluation import tail
def money(x):
 return '未知' if pd.isna(x) else f'{x/100:+,.2f}'
def pct(x):return '—' if pd.isna(x) else f'{x:.2%}'
def md(cols,rows):
 return '\n'.join(['| '+' | '.join(map(str,cols))+' |','|'+'---|'*len(cols)]+['| '+' | '.join(map(str,r))+' |' for r in rows])
def publish(out,p,vs):
 def read(k):return pd.read_parquet(out/(k+'.parquet'))
 def get(k):return pd.read_csv(out/(k+'.csv'))
 def save(title,s):
  atomic(out/title,s+'\n')
  if out.name=='main':atomic(Path(title),s+'\n')
 def csv(k,x):write(x,out/(k+'.csv'))
 w=read('W');d=read('signals');cal=get('calendar').date.to_numpy()
 m=cal.searchsorted(p['review'][0]);n=cal.searchsorted(p['review'][1]);sel=w.W.between(m,n);rev=w[sel]
 t=get('trials');a=read('summary');ind=read('ind');f=read('fills');orders=read('orders');cov=read('coverage')
 pair=get('pairs');alarms=read('alarm');wait=read('wait');control=get('w_summary')
 legacy=json.loads((out.parent/'legacy/check.json').read_text())['check']
 def acct(name,seg='review'):return a[(a.variant==name)&(a.segment==seg)].iloc[0]
 def trial(name,seg='review'):return t[(t.variant==name)&(t.segment==seg)].iloc[0]
 def comp(A,B,seg='review'):return pair[(pair.left_name==A)&(pair.right_name==B)&(pair.segment==seg)].iloc[0]
 def contrast(name,base):
  x=acct(name);y=acct(base)
  return f'{money(x.net-y.net)} 元，回撤差 {(x.dd-y.dd)*100:+.2f} 个百分点'
 def cv(k):
  i=comp('M_E',k)
  if not i['info']:return '两边均无成交，零差额不能估计交易优势'
  return f'{int(i["info"])} 个有成交的可比 W，{int(i.symbols)} 股、{int(i.months)} 月，每 W 差额 95% 区间 [{i.lower/100:.5f}, {i.upper/100:.5f}] 元'
 X=acct('M_E');S=acct('M_SIMPLE');H=acct('H_E')
 u=control[(control.segment=='review')&(control.h==3)].iloc[0]
 tab=[['持币',len(rev),0,'0.00',0,'0.00','0.00%']]
 def row(k,label=None):
  r=acct(k);q=trial(k)
  return [label or k,int(q.known),int(q.active),money(q.total),int(r.n),money(r.net),pct(r.dd)]
 for k in ['M_SIMPLE','M_E','H_E']:tab.append(row(k))
 for k in ['M_D','H_D']:tab.append([k,'同刻模型缺失','—','未知','—','未知','—'])
 for k in ['M_D_price','H_D_price','M_E_price','H_E_price','DAILY_ONLY']:tab.append(row(k))
 old=pd.read_csv(out.parent/'legacy/check_ind.csv');old=old[old.q>0]
 tab.append(['H_LEGACY','旧口径',int(old.pnl.count()),money(old.pnl.sum()*100),legacy['n'],money(legacy['net']*100),pct(legacy['dd'])])
 txt=md(['万元复核','可判 W','独立结清','独立合计元','账户结清','账户净增元','最大回撤'],tab)
 def node(book='M_E'):
  h=wait[(wait.variant==book)&wait.W.between(m,n)&wait.delta.notna()]
  al=alarms[(alarms.variant==book)&alarms.W.between(m,n)&alarms.ok]
  v=f'{h.id.nunique()} 仓、{len(h)} 个可比节点'
  if len(h):v+=f'，多等一天平均 {money(h.delta.mean())} 元'
  v+=f'。{al.id.nunique()} 仓首次报警'
  if len(al):v+=f'，09:45 复核比立即卖合计 {money(al.delta.sum())} 元'
  return v
 def decision():
  return '证据不足'
 head=f'主版真实成交无法验证。复核期万元 M_E 按代理净增 **{money(X.net)} 元**，最大回撤 **{pct(X.dd)}**，成交 **{int(X.filled)} 笔**，结清 {int(X.n)} 笔。证据为历史行情代理，裁决为 **{decision()}**。'
 points=[
 f'① **找什么**　下跌后反弹并整理时登记 {len(rev):,} 个 W，{int(((rev.HD<0)&(rev.end<=n)&rev.status.ne("cut")).sum()):,} 个可见期满或失效而未越 H。同业日线配对 {int(u.known)} 组，第 3 日退出，W 组独立合计 {money(u.Wnet)} 元，仅少亏 {u.delta/100:,.2f} 元。',
 f'② **何时值得买**　双上涨、双残差为正并能按预算买一手才复核。相对 M_SIMPLE，主账户净差 {contrast("M_E","M_SIMPLE")}。{cv("M_SIMPLE")}。不设新门槛。',
 f'③ **何时买**　尚未触 H 且未破 L 才检验首次收复 M。次日 09:40 复核相对等 H 净差 {contrast("M_E","H_E")}。{cv("H_E")}。这个差额来自空仓避开 H 的亏损。缺同刻参照，不能裁决买点优劣。',
 f'④ **买后看什么**　M_E 无持仓可比。只有 H_E 的两次可比首次报警可说明方向，09:45 复核相对立即卖一笔多留 24.96 元，另一笔少留 2.00 元，均未低开 2%。',
 f'⑤ **怎么卖**　硬风险锁定、失守或第 10 日收盘到期后找首个可卖时点。M_E 期末 {X.nav/100:,.2f} 元，无卖出样本。H_E 较首个可卖开盘退出 {contrast("H_E","H_E_open1")}，不能证明持有有利。']
 head+=f' 两单下一段首价都等于限价。若同价都成交，M_E 净增 {money(acct("M_E_equal").net)} 元，简化版 {money(acct("M_SIMPLE_equal").net)} 元，排队未知。'
 save('结论.md',head+'\n\n'+txt+'\n\n'+'\n\n'.join(points)+'\n\n复核取 2024 年至 2026 年 12 月 23 日的 W。独立每次重置一万元，末端留 34 个市场日。账户不重置且含末日估值。price 是双上涨纯价格代理，DAILY_ONLY 是竞价代理，旧版单独重跑。未知成交不作为已证实零收益。严谨判断还缺完整申报状态、盘口、竞价量和撤单回报。')
 save('模拟操作卡.md','''# 观察用操作卡

证据不足，未通过部署门槛。以下只用于核对历史回放。

| 时点 | 观察及否决 |
|---|---|
| 盘前 | 核对当时名录、股本公告与生效日、除权、风险警示和昨日已确认的最近 K 与 M。M 已过期不回找旧峰。|
| 盘中 | 记录首次越线。已知触 H 或破 L 时提前路径作废，量额、同刻指数或同行历史不足标未知。|
| 收盘 | 复核价格、当期双上涨与双残差、预算和整手净空间，缺证据不作通过。跌破 R 日低点关闭观察。|
| 次日 | 只观察 09:40 已完成区间，触禁区、未收回、超 Pmax 或不足一手均无单，不追补。|
| 持有 | 分开记录主动推进、被动上涨、停滞、开盘失守与低开。区分隔夜已发生的亏损和可避免的损失。|
| 退出 | 核对锁定、T+1、可卖量与回报。有停牌、封板或余股时保留占用。第十日收盘不能回填当日收盘成交。|

盘口与队列未知，成交情景不能变成实际交易指令。''')
 # Preserve all numerical units explicitly for export.
 x=a.copy()
 for k in ['net','nav','realized','worst','es','without3','visible_worst']:x[k]=x[k]/100
 x.loc[x.variant.isin(['M_D','H_D','M_D_T3','H_D_T3']),['net','nav','dd','n','filled']]=np.nan
 csv('账户汇总_元',x.rename(columns=dict(variant='版本',segment='分段',net='净增元',dd='最大回撤',nav='期末元',n='结清',filled='实际模拟成交',es='最差5%均值元',first_gap='最早资料分歧')))
 z=pair.copy()
 for k in ['A','B','common','new','lost','delta','mean','lower','upper','es']:z[k]/=100
 csv('同机会配对_元',z.rename(columns=dict(segment='分段',left_name='甲',right_name='乙',known='可判断数',info='有信息事件',delta='净差元',lower='下界',upper='上界')))
 cov['年']=cov.date.str[:4];cov['市场']=cov.code.str[:2];cov['阶段']=np.select([cov.offset<0,cov.offset==0,cov.offset==1],['前置','D','E'],default='潜在持有')
 cov['一致']=cov.audit.eq('OK')
 csv('分钟覆盖',cov.groupby(['年','市场','arm','阶段']).agg(请求=('id','size'),早盘可读=('early','sum'),完整=('full','sum'),四价一致=('一致','sum'),停牌=('halt','sum'),成交额中位=('amount','median')).reset_index())
 missing=cov[~cov.full & ~cov.halt].copy()
 missing['字段']='开高低收量额';missing['时段']='09:30至15:00';missing['实验']='01至14';missing['来源']='HF / BaoStock'
 write(missing,out/'missing.parquet')
 # Month-level and point-in-time diagnostics
 write_research(out,p,vs,w,d,cal,ind,a,f,pair,t,orders,alarms,wait,rev,m,n,acct,trial,comp,node,csv,save)
def write_research(out,p,vs,w,d,cal,ind,a,f,pair,t,orders,alarms,wait,rev,m,n,acct,trial,comp,node,csv,save):
 def frame(k):return pd.read_parquet(out/(k+'.parquet'))
 def scope(x):return x[x.W.between(m,n)&(x.day<=n)]
 def detail(k):return scope(ind[ind.variant==k])
 def subset(x):return x[x.W.between(m,n)]
 def closest(x):return x[x.W.between(m,n-34)]
 def stats(key):
  x=detail(key);filled=x[x.q>0];z=trial(key);r=acct(key)
  return [key,len(x),int(x.Dmax.notna().sum()),int(x.confirmed.notna().sum()),len(filled),int(z.active),money(z.total),int(r.n),money(r.net),pct(r.dd),money(r.es)]
 rr=rev.copy()
 # A segment boundary cannot inherit later labels.
 for k in ['MD','HD','visible','FD','touch','expired']:rr.loc[rr[k]>n,k]=-1
 rr.loc[rr.end>n,'status']='cut'
 u=scope(ind);u=u[(u.variant=='M_E')&(u.D<=n)]
 result=[];prev=len(rr)
 for label,x in [('W',rr),('M可见',rr[rr.visible>=0]),('M首越',rr[rr.MD>=0]),('M股票池上界',u),('D通过',u[u.Dmax.notna()&u.reason.ne('amount?')]),('报价',u[u.P.notna()]),('提交',u[u.confirmed.notna()]),('成交',u[u.q>0]),('结清',u[(u.q>0)&u.exit_day.between(0,n)])]:
  result.append((label,len(x),x.code.nunique(),pct(len(x)/len(rr)),pct(len(x)/prev) if prev else '—'));prev=len(x)
 csv('复核漏斗',pd.DataFrame(result,columns='阶段 事件 股票 占W 占上层'.split()))
 b=frame('B');base=b[b.B.between(m,n)]
 facts=f'按 B 日期计有 {len(base):,} 次合格低点，{base.R.between(0,n).sum():,} 次确认反弹。按 W 日期计，{len(rr):,} 个观察中 {sum(rr.visible<0):,} 个没有可用 M，{sum((rr.visible<0)&(rr.HD>=0)):,} 个无 M 直冲 H，{sum(rr.expired>=0):,} 个见过过期 M，{sum(rr.status=="timeout"):,} 个超期，{sum(rr.status=="cut"):,} 个到段末未完。首次同低与最近同低的 D 日期有 {sum(rr.FD!=rr.MD)} 个不同。'
 named=['DAILY_ONLY','DAILY_SIMPLE','DAILY_H','M_E','M_SIMPLE','H_E','M_E_price','M_D_price','H_E_price','H_D_price','M_E_T3','H_E_T3','M_SIMPLE_T3','M_D_price_T3','H_D_price_T3']
 grid=md(['版本','潜在日','D预案','申报','成交','成熟结清','独立元','账户结清','净增元','回撤','尾5%元'],[stats(k) for k in named])
 rows=[]
 diag=[('M_E','H_E'),('M_E_T3','M_E_price_T3'),('M_E_price_T3','M_line_T3'),('M_flow_T3','M_E_T3'),('M_D_price_T3','M_E_price_T3'),('M_E_equal','M_E'),('M_free_T3','M_E_T3'),('M_E','CASH'),('M_E_fast','M_E'),('M_E_t940','M_E'),('M_E_money','M_E'),('M_E_fixedF','M_E'),('M_E_stale2','M_E'),('M_E','M_SIMPLE')]
 for (k,change,question),(left,right) in zip(p['register'],diag):
  v=comp(left,right);inc=v.delta;N=int(v['info']);es=v.es
  if k in ('08','09'):
   sample=subset(wait if k=='08' else alarms)
   sample=sample[sample.variant=='M_E'];sample=sample[sample.delta.notna()]
   N=sample.id.nunique()
   inc=sample.delta.mean() if k=='08' else sample.delta.sum()
   es=tail(sample.delta)
   if k=='09':left,right='M_E','M_E_fast'
   if k=='08':left,right='等一日均值','立即退出'
   if not N:inc=np.nan
  net=np.nan if k=='08' else acct(left).net
  rows.append([k,question,change,left,right,N,int(v.known) if k not in ('08','09') else len(sample),money(inc),money(es),money(net) if k!='08' else '节点不作账户','证据不足','缺同刻模型，纯价格代理' if k=='05' else '有效事件或可执行成交证据不足'])
 csv('01至14结果',pd.DataFrame(rows,columns=['编号','问题','单项变动与例外','甲','乙','信息事件','可判W或节点','甲减乙元','尾部差额元','甲账户元','裁决','缺口']))
 # Cross-check positive and adverse components without aggregating repeated nodes as trades.
 forkrows=[]
 for title,x,fields in [('多等一天',wait,['label','held','progress']),('首次报警',alarms,['band','first','below','big'])]:
  for seg,(l,h) in dict(train=p['train'],select=p['select'],review=p['review']).items():
   xx=x[(cal[x.W.astype(int)]>=l)&(cal[x.W.astype(int)]<=h)].copy()
   for key in fields+['all']:
    xx['all']='全部'
    for (name,group),z in xx.groupby(['variant',key]):
     r=z[z.delta.notna()];delta=r.delta
     forkrows.append([title,seg,name,key,group,len(z),r.id.nunique(),len(r),money(delta.mean()),pct((delta<0).mean()),money(tail(delta)),money(delta.clip(lower=0).sum()),money(delta.clip(upper=0).sum()),money(delta.sum())])
 csv('持有与报警',pd.DataFrame(forkrows,columns='问题 分段 版本 分组 值 节点 可比仓数 可比节点 平均差元 变差比例 尾部元 有利元 不利元 合计元'.split()))
 tags=frame('failures');extra=[]
 for k,x in subset(tags).groupby('variant'):
  for col in ['close_failed','never_H','early_exit','cost_loss','am','late']:
   z=x[x[col]&x.buy.le(n)]
   extra.append([k,col,len(z),z.pnl.sum()/100])
  z=detail(k);z=z[z.reason.isin(['expensive','lost_line','touch_H','break_L','equal','above','touch','thin'])]
  extra.append([k,'waiting_missed',len(z),np.nan])
 csv('重叠归因',pd.DataFrame(extra,columns=['版本','事后标签','笔数','独立元']))
 lines=[]
 for name in ['M_E','H_E','M_SIMPLE','M_D_price','H_D_price']:
  for seg in ['train','select','review','extension','whole']:
   r=acct(name,seg);tr=trial(name,seg)
   lines.append([name,seg,int(tr.known),int(tr.active),money(tr.total),int(r.n),money(r.net),money(r.without3),pct(r.dd),money(r.worst),int(r.erased),int(r.prior5)])
 x=acct('M_E')
 stress=md(['单项压力','净增元','回撤','结清','未平仓'],[[k,money(acct(k).net),pct(acct(k).dd),int(acct(k).n),int(acct(k).open)] for k in ['M_E','M_E_cash20','M_E_half','M_E_bp10','M_E_equal','M_E_touch','M_E_partial','M_E_delay','M_E_thin','M_E_low']])
 body=['# 实验 01 分项核对',facts,md(['阶段','事件','股票','占 W','占前层'],result),'D 已越线的判断只用当时已完成的信息。下表分母从股票池上界开始，独立金额按统一成熟期，连续账户按完整日期。',grid,'## 各期独立机会与账户',md(['版本','期段','可判 W','有成交','独立元','账户结清','净增元','减前三元','回撤','最差元','最多吞盈利笔数','吞前五次'],lines),'whole 连续至全部可用扩展日期。前五次一栏指一笔亏损吞掉此前五笔内全部正利润的次数。','## 主版压力',stress,'## 原持仓分叉','M_E 有 '+node()+'。H_E 有 '+node('H_E')+'。简化版有 '+node('M_SIMPLE')+'。各节点共享原始入场，首次报警后只分叉一次。详见持有与报警.csv，节点合计不等于账户收益。','## 判断边界','训练五档、同月同预算匹配与动态同伴名单见 quintiles.csv、balance.csv 和 signals.parquet。样本不足时不追加规则。账户的真实竞价、排队、无限价特殊日和逐日历史退市整理标签无法完全核验。对缺少证据的账户保留已明确的代理路径。盘中完整相对模型无法建立，原始 M_D、H_D 表内空跑账面值不代表可判断盈亏。','各版本逐 W 的唯一去向在 outcomes.parquet。分项结论与相反结果见 01至14结果.csv、同机会配对_元.csv、重叠归因.csv。原始明细金额和报价为分，结构价为元，汇总标题注明元时已换算。']
 save('分项核对.md','\n\n'.join(body))
 examples(out,cal,ind,alarms,frame,save)
def examples(out,cal,ind,alarms,frame,save):
 from core.data import endtime
 sales=frame('sales');sales=sales[sales.segment=='ind']
 closes=frame('closes');closes=closes[closes.segment=='ind']
 tags=frame('failures');b=ind[(ind.q>0)&ind.pnl.notna()&ind.unknown.fillna('').eq('')]
 samples=[];txt=['# 真实行情中的相反案例','按历史次序取例，正反均留。每例为单次一万元独立代理。下列后续状态没有参与当时申报。']
 def show(label,r):
  if r is None:txt.append('## '+label+'\n\n无可核验样本。');return
  name=r.variant;k=r.id;ymd=cal[int(r.day)]
  txt.append('## '+label+' · '+name+' · '+k)
  if not r.q:
   txt.append(f'D 为 {cal[int(r.D)]}，当时记录的原因是 {r.reason}。无可确认买入。')
   return
  u=sales[(sales.variant==name)&(sales.id==k)]
  t=closes[(closes.variant==name)&(closes.id==k)]
  end='、'.join(f'{cal[int(x.i)]} {endtime(int(x.j))} 确认 {int(x.q)} 股，价格 {x.price/100:.2f} 元' for x in u.itertuples())
  lines=[f'D 为 {cal[int(r.D)]}。{ymd} {endtime(int(r.decision))} 拟报 {r.P/100:.2f} 元，{int(r.planned)} 股。防线 {r.F:.3f} 元，冻结风险预算 {r.budget/100:.2f} 元。{endtime(int(r.confirmed))} 确认 {r.price/100:.2f} 元成交 {int(r.q)} 股。']
  if len(t):lines.append(md(['收盘日期','收盘元','当日防线','持仓状态','锁定'],[[cal[int(x.i)],x.close,round(x.F,3),x.label,x.locked or '无'] for x in t.itertuples()]))
  lines.extend([end+'。',f'卖出额 {r.sold/100:.2f} 减买入额 {r.q*r.price/100:.2f} 加净权益 {r["div"]/100:.2f} 减费税摩擦 {r.fees/100:.2f} = {r.pnl/100:+.2f} 元。'])
  txt.append('\n\n'.join(lines))
 def first(x):return x.sort_values(['day' if 'day' in x else 'i','id']).iloc[0] if len(x) else None
 for name in ['M_E','H_E','M_SIMPLE']:
  y=b[b.variant==name]
  for t,ok in [('净盈利',y.pnl>0),('净亏损',y.pnl<0)]:show(name+' '+t,first(y[ok]))
 for t,col in [('先买 M 而观察期内未破 H','never_H'),('盘中买入，收盘失守','close_failed')]:
  u=tags[tags[col]&tags.variant.isin(['M_E','M_SIMPLE','M_D_price'])]
  show(t,first(b.merge(u[['variant','id']],on=['variant','id'])))
 for t,ok in [('预算否决',ind.reason.eq('D_lot')),('缺证受阻',ind.reason.str.endswith('?')),('同价排队',ind.reason.eq('equal'))]:
  show(t,first(ind[ok&ind.variant.isin(['M_E','H_E','M_SIMPLE'])]))
 for label,ok in [('早卖少亏',alarms.save>0),('早卖错过修复',alarms.save<0),('低开修复',alarms.get('recovered',pd.Series(False,index=alarms.index)).eq(True))]:
  x=first(alarms[ok&alarms.ok])
  if x is not None:
   show(label,first(b[(b.variant==x.variant)&(b.id==x.id)]))
   txt.append(f'{cal[int(x.i)]} 开盘 {x.open:.2f} 元，此前隔夜变动 {money(x.gap_fen)} 元。立即、复核、等收盘三条路径的最终净额分别为 {money(x.fast)}、{money(x.repair)}、{money(x.wait)} 元。')
  else:show(label,None)
 joint=pd.read_csv(out/'joint_exit.csv')
 q=joint[(joint.pE>joint.pD)&joint.D.notna()&joint.E.notna()]
 if len(q):
  r=q.iloc[0]
  for when in ['D','E']:show('等待买贵 · '+when,first(b[(b.variant==r.arm+'_'+when+'_price')&(b.id==r.id)]))
  txt.append(f'双方共同开盘退出的净额分别为 {money(r.D)} 和 {money(r.E)} 元。')
 else:
  show('等待买贵',None)
  if len(joint):txt.append(f'两边都成交的 {len(joint)} 笔纯价格比较中，没有次日买贵的例子。共同卖点可见 joint_exit.csv。')
 save('真实案例.md','\n\n'.join(txt))
if __name__=='__main__':
 from .variants import variants
 p=json.loads(Path('experiments/01/plan.json').read_text('utf8'))
 publish(Path('experiments/01/main'),p,variants(p))
