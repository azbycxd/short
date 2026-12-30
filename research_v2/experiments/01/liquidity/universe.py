from pathlib import Path
import sys,os,json
HERE=Path(__file__).resolve().parent
LAB=HERE.parents[2]
PREV=HERE.parent/'elastic_entry'
os.chdir(LAB)
sys.path[:0]=[str(LAB),str(PREV)]
import pandas as pd, numpy as np
from core.execution import tick,limits,down,size,Limits
P=json.loads((HERE.parent/'plan.json').read_text('utf8'))
CAL=pd.read_csv(HERE.parent/'main/calendar.csv').date.to_numpy()
CACHE=HERE/'cache'
CACHE.mkdir(exist_ok=True)
def pool():
    x=pd.read_parquet(PREV/'明细/events.parquet')
    y=x[x.structure.eq('')&~x.limit&~x.gate.isin(['SME','ST','price'])].copy()
    assert len(y)==2454 and y.shares.notna().all()
    y['cap_y']=y.C*y.shares/1e8
    y['amt_y']=y.amount/1e8
    y['amt_known']=y.D_date<P['post']
    y['amt_ok']=y.amt_known&y.amt_y.ge(5)
    y['cap_ok']=y.cap_y.ge(200)
    y['bucket']=np.select([y.cap_ok&y.amt_ok,y.cap_ok,y.amt_ok],['both','cap_only','amt_only'],default='neither')
    def lots(z,cash):
        b=Limits(down(z.F),min(3000,limits(z.pc,0,z.D_date)[1]-1),down(z.L-z.A),down(z.H),0)
        return size(tick(z.C),b,cash,cash//100,z.D_date,5,100)
    y['fixed_q']=[lots(z,1000000) for z in y.itertuples()]
    # Data acquisition buffer only. Account plan always recomputed on actual equity.
    y['prefetch']=[lots(z,1200000)>0 for z in y.itertuples()]
    y['E']=y.D+1
    y['E_date']=[CAL[i] if i<len(CAL) else '' for i in y.E]
    assert y.fixed_q.gt(0).sum()==1065 and (y.bucket.eq('neither')&y.fixed_q.gt(0)).sum()==886
    return y.reset_index(drop=True)
if __name__=='__main__':
    y=pool()
    print(y.groupby(['segment','bucket']).agg(base=('code','size'),fixed=('fixed_q',lambda a:sum(a>0)),fetch=('prefetch','sum')))
    print(y[y.prefetch].groupby(y.E_date.str[:4]).size())
    f=y[y.prefetch & y.E_date.lt('2026-08-07')]
    print(f.code.nunique(),sum(not Path('cache/min1',c+'.parquet').exists() for c in set(f.code)))
    print('late',len(y[y.prefetch & y.E_date.ge('2026-08-07')]))
