"""Use only payment dates on actual new positions, and update only the affected accounts."""
from accounts import *
from collections import defaultdict
import csv

def apply_dates(m):
    for path in (CACHE/'pay').glob('*.csv'):
        with path.open(encoding='utf-8-sig') as f:
            for z in csv.DictReader(f):
                k=(m.ids[z['code']],m.md.get(z['dividOperateDate']))
                if k in m.bonus and z['dividPayDate']:
                    c,s,_,n=m.bonus[k]
                    m.bonus[k]=(c,s,z['dividPayDate'],n)

def correct(m):
    src=WORK/'replay'
    dst=WORK/'credited'
    dst.mkdir(exist_ok=True)
    read=lambda k:pd.read_parquet(src/(k+'.parquet'))
    rights=read('rights')
    keys=set((z.segment,z.variant) for z in rights.itertuples() if not z.pay and m.bonus[m.ids[z.code],z.i][2])
    ind=read('ind')
    y=read('signals')
    old=pd.read_csv(src/'summary.csv')
    store=defaultdict(list)
    results=[]
    m.holdres={}
    for seg in SEGS:
        if seg=='review':freeze(results)
        g=eligible(y,seg)
        for z in old[old.segment==seg].to_dict('records'):
            if (seg,z['variant']) in keys:
                sc=z['scenario']
                sub=ind[(ind.segment==seg)&(ind.scenario==sc)]
                z=simulate(m,g,seg,sc,z['group'],z['rule'],sub,store)
            results.append(z)
    t=pd.DataFrame(results)
    t['increment']=t.net-t.merge(t[t.rule.eq('N')],on=['group','scenario','segment'],suffixes=('','_n'),how='left').net_n
    diff=t[['variant','segment','net','orders','n','dd']].copy()
    diff[['old_net','old_orders','old_n','old_dd']]=old[['net','orders','n','dd']]
    diff['change']=diff.net-diff.old_net
    print('affected',len(keys),'net changed',sum(diff.change!=0),'order changes',sum(diff.orders!=diff.old_orders),flush=True)
    write(diff[pd.MultiIndex.from_frame(diff[['segment','variant']]).isin(keys)],HERE/'明细/到账修正_分.csv')
    savebook(dst,store)
    for file in src.glob('*.parquet'):
        key=file.stem
        if key in ('signals','ind'):continue
        base=read(key)
        mask=pd.MultiIndex.from_frame(base[['segment','variant']]).isin(keys)
        new=pd.read_parquet(dst/file.name) if (dst/file.name).exists() else base.iloc[:0]
        write(pd.concat([base[~mask],new],ignore_index=True),dst/file.name)
    write(t,dst/'summary.csv')
    print('missing payments',pd.read_parquet(dst/'rights.parquet').pay.eq('').sum(),flush=True)
if __name__=='__main__':
    with (WORK/'market.bin').open('rb') as f:m=pickle.load(f)
    apply_dates(m)
    correct(m)
