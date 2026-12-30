"""Read only the frozen 01 material. Every output, including scratch, is local."""
import sys, os, hashlib, json, collections, copy
from pathlib import Path
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
os.chdir(HERE.parents[2])
sys.path.insert(0, str(Path.cwd()))
def offline(event, args):
    if event.startswith('socket.') and event!='socket.gethostname':
        raise RuntimeError('offline run')
sys.addaudithook(offline)
import pandas as pd
import numpy as np
from core.data import Market, minutes, good, write
from core.intraday import minute_source
from core.execution import tick, down, buy, sell, limits
from lab.needs import pool
from lab.book import periods
from strategies.rebound_reaccel.shape import local, eps

def load(p):
    return json.loads(p.read_text('utf8'))
def save(p, v):
    p.write_text(json.dumps(v, ensure_ascii=False, indent=2, default=lambda a:a.item())+'\n','utf8')
def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()
def old(k):
    return pd.read_parquet(BASE/'main'/(k+'.parquet'))
P = load(BASE/'plan.json')
V = load(BASE/'variants.json')['M_E']
SPEC = load(HERE/'protocol.json')
assert V == dict(stage='E', arm='M', bp=5, cap=.01, risk=.01, cash=10000, model='res')
def frozen():
    manifest = load(BASE/'final.json')
    audit = {}
    for key, path in [('code',Path.cwd()),('files_verified',BASE/'main'),('checks_verified',BASE/'main_checks')]:
        for file, ref in manifest[key].items():
            f = path/Path(file.replace('\\','/'))
            h = digest(f)
            assert h == ref, (file,ref,h)
            audit[f.relative_to(Path.cwd()).as_posix()] = h
    return audit

def scan_w(m, z, end):
    s = z.s
    t = m.valid[s]
    w = t.searchsorted(z.W)
    t = t[t.searchsorted(z.G):min(t.searchsorted(end,'right'),w+P['shape']['watch_days']+1)]
    f = m.f[s,t]
    h,l,c = [np.round(a[s,t]*f,8) for a in (m.h,m.l,m.c)]
    u = m.f[s,z.W]
    H,R = round(z.H*u,8),round(z.Rlo*u,8)
    for j in range(t.searchsorted(z.W)+1,len(t)):
        k,a,L,M,expired,_ = local(h[:j],l[:j],0,H)
        if a>=0 and not expired and h[j]>M+eps:
            return dict(id=z.id,code=z.code,s=s,B=z.B,R=z.R,W=z.W,D=t[j],arm='M',G=z.G,K=t[k],
                        peak=t[a],known=t[j-1],F=M/f[j],H=H/f[j],L=L/f[j],U=z.U*u/f[j],
                        A=z.A*u/f[j],Rlo=R/f[j],Blo=z.Blo*u/f[j],
                        giveback=(H-L)/(H-z.Blo*u),pull_days=k,rise_days=j-k), 'M',t[j]
        if h[j]>=H-eps:
            return None,'H_first',t[j]
        if c[j]<R-eps:
            return None,'broken',t[j]
    return None,'timeout' if len(t)-t.searchsorted(z.W)>P['shape']['watch_days'] else 'cut',t[-1]

def universe(m):
    w = old('W')[['id','code','s','B','R','W','G','H','A','Rlo','U','Blo']]
    rows = []
    trail = []
    ends = {j:(seg,b) for seg,(a,b) in periods(m).items() if seg!='whole' for j in range(a,b+1)}
    for z in w.itertuples(index=False):
        assert m.codes[z.s]==z.code
        a,why,last = scan_w(m,z,m.n-1)
        seg,end = ends[z.W]
        if a:
            assert scan_w(m,z,a['D'])[0]['F']==a['F']
            rows.append(dict(**a,segment=seg,in_period=a['D']<=end))
        trail.append((seg,'cut' if last>end else why,min(last,end),why,last))
    w[['segment','state','through','whole_state','last_seen']] = pd.DataFrame(trail)
    d = pool(m,pd.DataFrame(rows).sort_values(['D','code']).reset_index(drop=True))
    # Only now compare the original table; import legacy-only residuals and unused nearest resistance.
    ref = old('signals').query("arm=='M'").set_index('id')
    assert len(ref)==len(d) and set(ref.index)==set(d.id)
    ref = ref.loc[d.id].reset_index()
    for k in 'W D s G K peak F H L U A Rlo giveback bound shares amount high low pc C'.split():
        np.testing.assert_allclose(d[k],ref[k],rtol=1e-10,atol=1e-9,equal_nan=True,err_msg=k)
    assert (d.gate.fillna('')==ref.gate.fillna('')).all()
    d[['near','res_pc','res_o']] = ref[['near','res_pc','res_o']]
    d['structure'] = np.select([d.high>=d.H-eps,d.low<d.L-eps,d.C<=d.F+eps,d.C<d.Rlo-eps],
                               ['touch_H','break_L','lost_line','lost_R'],default='')
    d['limit'] = [tick(z.C)>=limits(z.pc,0,m.d[z.D])[1] for z in d.itertuples()]
    d['pool'] = d.gate
    d.loc[d.gate.eq('amount?') & d.amount.lt(P['min_signal_amount_cny']),'pool']='amount'
    d['base_ok'] = d.pool.eq('') & d.structure.eq('') & ~d.limit
    assert not (d.base_ok & ~d.bound).any()
    d['D_date'] = m.d[d.D]
    d['W_date'] = m.d[d.W]
    write(w,m.out/'observations.parquet')
    write(d,m.out/'first.parquet')
    print('reconstructed',len(w),len(d),d.bound.sum(),d.base_ok.sum(),flush=True)
    return w,d

def prepare(out):
    out.mkdir(parents=True,exist_ok=True)
    before=frozen()
    print('hashes',len(before),flush=True)
    save(out/'before.json',before)
    m=Market(P,out)
    np.testing.assert_array_equal(m.d,pd.read_csv(BASE/'main/calendar.csv').date)
    w,d=universe(m)
    minutes(m)
    minute_source(m,d)
    return m,w,d
