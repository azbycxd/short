"""Numerical audit only. Check inherited near-cent rounding without overwriting any published table."""
from replay import *
import re

class NearCent(Rebound):
    def bounds(self,z,early,top):
        b=super().bounds(z,early,top)
        def floor(px):
            return int(np.floor(px*100+1e-5))
        return Limits(floor(z.F),b.ceiling,floor(z.L-z.A),floor(z.H),b.minimum)

def verify(m,d,dst):
    rows=[]
    checks=[]
    groups=collections.defaultdict(list)
    for z in d[d.base_ok].itertuples():
        groups[z.D].append(z)
    for ratio in [0,1]:
        v=config('N',ratio,'strict')
        a=Rebound(P,v)
        b=NearCent(P,v)
        for z in d[d.base_ok].itertuples():
            orig=plan(m,a,z,CAPITAL)
            test=plan(m,b,z,CAPITAL)
            lo,up=limits(z.pc,0,m.d[z.D])
            u,w=(agent.bounds(z,True,up-1) for agent in (a,b))
            assert orig['reason']==test['reason'] and orig.get('Dqty')==test.get('Dqty')
            def net(bound):
                return sell(bound.target,100,m.d[z.D],5)-buy(tick(z.C),100,m.d[z.D],5)
            rows.append([ratio,z.id,z.segment,z.in_period,u.target,w.target,u.stress,w.stress,u.floor,w.floor,
                         orig.get('Dmax'),test.get('Dmax'),net(u),net(w)])
        for seg in ('train','select','review','extension','whole'):
            original=collections.defaultdict(list)
            rounded=collections.defaultdict(list)
            acc=portfolio(m,a,groups,seg,'N',original)
            other=portfolio(m,b,groups,seg,'N',rounded)
            assert original['nav']==rounded['nav']
            for key in ['orders','fills']:
                fields=['id','reason','P','planned','q','price','paid','pnl','exit_day']
                vals=lambda store:[tuple(r.get(k) for k in fields) for r in store[key]]
                assert vals(original)==vals(rounded)
            checks.append((seg,ratio,acc['orders'],acc['n'],acc['net'],other['net']))
    dst.mkdir()
    write(pd.DataFrame(rows,columns='ratio id segment in_period H H_test S S_test M M_test Dmax Dmax_test G100 G100_test'.split()),dst/'分位取整.csv')
    write(pd.DataFrame(checks,columns='segment ratio orders filled frozen_net test_net'.split()),dst/'取整对照.csv')
    print('tick check',checks,flush=True)

if __name__=='__main__':
    folder,target=sys.argv[1:]
    assert re.fullmatch('work[0-9]+',folder) and re.fullmatch('取整核查[0-9]*',target)
    scratch=HERE/folder
    scratch.mkdir()
    m,w,d=prepare(scratch)
    verify(m,d,HERE/target)
    assert frozen()==load(scratch/'before.json')
