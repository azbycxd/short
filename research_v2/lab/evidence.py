"""Robustness to unresolved queue outcomes and actual account concentration."""
import sys,json
from pathlib import Path
import numpy as np,pandas as pd
from core.data import write,atomic,endtime
from core.evaluation import blocks,tail
from lab.report import md,money,pct
def check(src):
 out=src.parent/(src.name+'_checks')
 def read(k):return pd.read_parquet(src/(k+'.parquet'))
 p=json.loads((src.parent/'plan.json').read_text('utf8'))
 cal=pd.read_csv(src/'calendar.csv').date.to_numpy();start=cal.searchsorted(p['review'][0]);end=cal.searchsorted(p['review'][1])
 review=lambda x:x[x.segment=='review']
 w=read('W');w=w[w.W.between(start,end-34)&(w.end<=end)]
 ind=read('ind');f=review(read('fills'));o=review(read('orders'));acc=review(read('summary'))
 a=read('alarm');h=read('wait')
 data=[]
 for name,ref in [('M_E','M_SIMPLE'),('M_E','H_E'),('M_D_price_T3','M_E_price_T3'),('H_D_price_T3','H_E_price_T3')]:
  frames=[]
  for variant in [name,ref]:
   x=pd.read_parquet(src/'outcomes.parquet',filters=[('variant','=',variant)]).set_index('id')
   y=ind[ind.variant==variant]
   exclude=y[(y.day>end)|(y.exit_day>end)|y.reason.isin(['equal','thin','touch'])].id
   v=x.loc[w.id].copy();v.loc[v.index.isin(exclude),'net']=np.nan;frames.append(v)
  l,r=frames
  mask=l.net.notna()&r.net.notna()
  info=(mask&(l.hit|r.hit)).sum()
  delta=(l.net[mask]-r.net[mask]).to_numpy()
  lo,hi=blocks(cal[w.W.to_numpy()[mask.to_numpy()]],delta,cal[start],cal[end],p)
  data.append([name,ref,int(mask.sum()),int(info),delta.sum()/100,lo/100 if info else np.nan,hi/100 if info else np.nan])
 write(pd.DataFrame(data,columns='甲 乙 排除同价触价薄量后W 信息数 净差元 下界元 上界元'.split()),out/'排队未知的配对.csv')
 orders=review(read('orders'))
 # Five questions, with additional position-level evidence for the only E path with fills.
 x=ind[ind.variant.eq('H_E')&ind.W.between(start,end-34)&ind.exit_day.between(0,end)&ind.q.gt(0)]
 variants=['H_E_open1','H_E_fast','H_E_wait','H_E_t940','H_E_t950','H_E_warn','H_E_lineonly','H_E_L','H_E_money','H_E_close','H_E_low','H_E_fixedF','H_E_trail','H_E_target','H_E_stale1','H_E_stale2','H_E_stale3','H_E_max8','H_E_max12']
 rec=[]
 for v in variants:
  y=ind[ind.variant==v]
  z=x.merge(y,on='id',suffixes=('_base','_new'))
  assert (z.q_base==z.q_new).all() and (z.price_base==z.price_new).all()
  z=z[z.exit_day_new.between(0,end)&z.unknown_new.fillna('').eq('')]
  delta=z.pnl_new-z.pnl_base
  r=acc[acc.variant==v].iloc[0];base=acc[acc.variant=='H_E'].iloc[0]
  rec.append([v,len(z),sum(delta>0),sum(delta<0),delta.clip(lower=0).sum()/100,delta.clip(upper=0).sum()/100,delta.sum()/100,tail(delta)/100,(r.net-base.net)/100,r.net/100,r.dd,r.n,r.missed])
 write(pd.DataFrame(rec,columns='控制 同入场仓 有利 不利 挽回元 放弃元 合计元 差额尾5%元 账户差元 账户净元 回撤 结清 错过'.split()),out/'H持有退出控制.csv')
 rows=[]
 for label in ['M_E','M_SIMPLE','H_E','M_E_equal','M_D_price','H_D_price']:
  z=f[f.variant==label]
  for r in z.itertuples():
   rows.append((r.id,label,r.q,r.price,cal[r.day],cal[r.exit_day],r.peak,r.unavailable_peak,r.pnl,r.worst,r.budget,r.pnl<-r.budget,r.day1<0,r.peak>0>r.pnl,max(0,r.peak-r.pnl) if pd.notna(r.peak) else np.nan))
 write(pd.DataFrame(rows,columns='观察 版本 股数 价格分 入场 退出 可卖峰值分 不可卖峰值分 净额分 可见盘中最差分 预算分 穿透 首日跌 浮盈转亏 回吐分'.split()),out/'峰值与尾部.csv')
 # A separate always-cash control, exactly one observation for each market day.
 cash=pd.DataFrame({'date':cal[start:end+1],'available':p['cash_cny']*100,'frozen':0,'shares':0,'nav':p['cash_cny']*100,'net':0})
 write(cash,out/'CASH_review_fen.parquet')
 detail=[];paths=read('path');sales=read('sales')
 for variant in ['M_E_equal','H_D_price','M_D_price']:
  z=f[f.variant==variant].sort_values('pnl')
  if z.empty:continue
  for r in pd.concat([z.head(1),z.tail(1)]).drop_duplicates('id').itertuples():
   left=paths[(paths.segment=='review')&(paths.variant==variant)&(paths.id==r.id)]
   right=sales[(sales.segment=='review')&(sales.variant==variant)&(sales.id==r.id)]
   buyfee=r.paid-r.price*r.q
   detail.extend(['## '+r.id+' · '+variant,
    f'{cal[r.day]} {endtime(r.decision)} 申报上限 {r.P/100:.2f} 元，事先定 {r.planned} 股。{endtime(r.confirmed)} 确认首价代理 {r.price/100:.2f} 元，成交 {r.q} 股。买入费用 {buyfee/100:.2f} 元。',
    md(['日期','收盘元','剩余股','应计净权益元','锁定原因'],[[cal[t.i],t.mark/100,t.q,t.div/100,t.lock or '无'] for t in left.itertuples()]),
    '；'.join(f'{cal[t.i]} {endtime(t.j)} 按 {t.price/100:.2f} 元卖出 {t.q} 股，扣费后 {t.net/100:.2f} 元' for t in right.itertuples())+'。',
    f'手算为 {r.sold/100:.2f} − {r.price*r.q/100:.2f} + {r.div/100:.2f} − {buyfee/100:.2f} − {(r.fees-buyfee)/100:.2f} = {r.pnl/100:+.2f} 元。'])
 atomic(out/'成交情景手算.md','# 同价和纯价格代理的真实正反样本\n\n复核期按各情景账户净额取两端，用于核账。主版两次同价都不计成交，以下 M_E_equal 专门说明若能成交会怎样。D_price 缺同刻参照，只验证价格路径。\n\n'+'\n\n'.join(detail)+'\n')
 # Preserve raw market status scope and first divergence by version.
 uni=pd.read_csv(src/'universe.csv').set_index('code')
 y=f.copy();y['listed_sessions']=y.day-y.code.map(uni.ipo);y['to_last']=y.code.map(uni.delist)-y.day
 y['near_delist']=(y.to_last<30)&(y.code.map(uni.delist)<len(cal))
 write(y[['variant','id','code','day','listed_sessions','to_last','near_delist']],out/'上市与退市窗口.csv')
if __name__=='__main__':check(Path('experiments/01')/sys.argv[1])
