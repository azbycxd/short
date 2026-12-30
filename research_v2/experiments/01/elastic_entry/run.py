"""From research_v2, python -B experiments/01/elastic_entry/run.py work1"""
from evidence import *
import re

def verify_inputs(out):
    counts={}
    for f,folder in [('old',Path('..')),('new_inputs',Path('.')),('pay_hash',BASE/'payout')]:
        data=load(BASE/(f+'.json'))
        for k,v in data.items():
            path=folder/k.replace('\\','/')
            assert digest(path)==v,path
        counts[f]=len(data)
    save(out/'protected.json',counts)
    print('inputs',counts,flush=True)

def main():
    folder=sys.argv[1]
    assert re.fullmatch(r'work[0-9]+',folder)
    out=HERE/folder
    out.mkdir()
    verify_inputs(out)
    m,w,d=prepare(out)
    x=prepare_signals(m,d)
    run_books(m,x)
    diagnostic(m,x)
    from audit import audit
    audit(m,w,x)
    from analysis_tables import tables
    tables(out)
    assert frozen()==load(out/'before.json')
    save(out/'complete.json',dict(frozen=True,protocol=digest(HERE/'protocol.json'),base=SPEC['base'],
                                  code={p.name:digest(p) for p in sorted(HERE.glob('*.py'))}))
    print('verified',folder,flush=True)

if __name__=='__main__':
    main()
