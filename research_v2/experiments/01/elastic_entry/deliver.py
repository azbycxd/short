"""Compare independent clean runs, export Chinese ledgers alongside frozen raw tables."""
from source import *
import shutil, re

def quote_check(a,dst):
    b=pd.read_csv(a/'order_audit.csv')
    b=b[(b.variant=='N_0_strict') & b.segment.eq('whole')].copy()
    old=pd.read_parquet(a/'minutes.parquet').set_index(['code','date'])
    for j,row in b.iterrows():
        key=row.id[:9],row.E
        if key not in old.index:
            continue
        v=pd.read_csv(old.loc[key,'src'],dtype={'time':str})
        v=v[v.date==row.E].set_index(v.loc[v.date==row.E,'time'].str[8:12])
        b.loc[j,'Bao0940_fen']=tick(v.loc['0940','close'])
        b.loc[j,'Bao_next_fen']=tick(v.loc['0945','open'])
    w=b[b.E.ge('2024-01-01')]
    assert len(w)==6 and (w.limit_fen==w.Bao0940_fen).all() and (w.first_fen==w.Bao_next_fen).all()
    write(b,dst/'双源报价核查.csv')

def summaries(a,dst):
    def table(k):
        return pd.read_parquet(a/(k+'.parquet'))
    dates=pd.read_csv(a/'calendar.csv').date.to_numpy()
    label={'train':'训练','select':'核查','review':'复核','whole':'全期连续','extension':'补充'}
    modes={'strict':'严格','equal':'假设同价可成','bp10':'摩擦翻倍'}
    t=table('summary')
    t['资金口径']=t.segment.map(label)
    t['撮合']=t.scenario.map(modes)
    t['收益风险比']=t.ratio.map({0:'只要求G正',1:'至少1比1'})
    cols=['资金口径','撮合','收益风险比','rule','ind_D','ind_submit','ind_fill','ind_n','ind_net',
          'orders','missed','filled','n','open','net','vs_N','ratio_gain','nav','dd','worst','without3','erased','flip','streak']
    v=t[cols].copy()
    for k in 'ind_net net vs_N ratio_gain nav worst without3'.split():
        v[k]=v[k]/100
    v.dd=(100*v.dd).round(6)
    v.columns='区间 情景 门槛 过滤 独立预案 独立可报 独立成交 独立结清 独立结清合计元 账户提交 资金冲突 账户成交 结清 未结 账户净增元 相同门槛较N元 相同过滤较1比1元 期末权益元 最大回撤百分比 最差一笔元 账扣前三盈利后元 单笔最多吞掉此前盈利笔数 从盈利翻亏次数 最长连亏'.split()
    write(v,dst/'账户对照_元.csv')
    f=table('fills')
    f['buy_date']=dates[f.day]
    f['out_date']=[dates[i] if i>=0 else '' for i in f.exit_day]
    c=f[['segment','variant','id','buy_date','price','q','paid','out_date','why','sold','day1','gap','later','div','fees','pnl','mark']].copy()
    for k in 'price paid sold day1 gap later div fees pnl mark'.split():
        c[k]=c[k]/100
    c.segment=c.segment.map(label)
    c.columns='区间 账户 观察号 买入日 成交价元 股数 买入支出元 卖出日 原退出触发 卖出毛额元 当日元 隔夜元 其后元 净权益分配元 费税摩擦元 结清净损益元 含未结贡献元'.split()
    write(c,dst/'账户逐笔_元.csv')
    o=table('orders')
    o['E']=dates[o.day]
    o['first']=o.id.map(table('paths').set_index('id')['first'])
    # The comparison quote for a blocked order is ex post and never a submitted order.
    k=o[(o.segment=='review') & o.variant.isin(['N_0_strict','N_1_strict','ABC_0_strict','M_E_1_strict'])].copy()
    k=k[['variant','id','E','check','pmax','P','planned','G','loss','reserve','reason','by','first','q']]
    for col in ['pmax','P','G','loss','reserve']:
        k[col]=k[col]/100
    k.columns='账户 观察号 E日 复核价元 最高允许价元 可报限价元 计划股数 净空间元 压力损失元 需冻结元 结果 占用者 事后区间首价元 实成股数'.split()
    write(k,dst/'复核报价_元.csv')
    y=pd.read_csv(a/'annual.csv')
    for k in ['start','end','net']:
        y[k]=y[k]/100
    y.dd=(100*y.dd).round(6)
    y.columns='账户 年度 年初元 年末元 净增元 年内最大回撤百分比'.split()
    write(y,dst/'逐年连续_元.csv')
    x=table('events')
    p=table('paths')
    b=x[x.in_period&x.base_ok].merge(p,on=['id','segment'])
    b['year']=b.D_date.str[:4]
    b['unseen']=~b.code.isin(b[b.segment.eq('train')].code)
    b['diagnostic']=np.select([b.D_reason.eq('D_lot'),b.D_reason.eq('space'),b.P.notna()],
                               ['budget','space','quote'],default='recheck')
    b['peer_changed']=b.pass_ABC.ne(b.alt_pass)
    b['drop_D_changed']=b.pass_ABC.ne(b.pass_PRE)
    write(b.rename(columns={'G_x':'H_first_day','G_y':'G_fen'}),dst/'价格诊断逐条.csv')
    g=[]
    for k in ['diagnostic','pass_ABC','year','unseen','all']:
        groups=['segment']+([k] if k!='all' else [])+(['pass_ABC'] if k in ['year','unseen'] else [])
        for values,r in b.groupby(groups):
            z=r.r3.dropna()
            g.append(dict(grouping=k,group='|'.join(map(str,values)),D=len(r),n=len(z),mean3=z.mean(),
                          median3=z.median(),positive=z.gt(0).sum(),negative=z.lt(0).sum(),
                          mean1=r.r1.mean(),mean5=r.r5.mean(),peer_changes=r.peer_changed.sum(),no_D_changes=r.drop_D_changed.sum()))
    write(pd.DataFrame(g),dst/'价格诊断分层.csv')
    frozen_tables=['observations','events','ind','plans','orders','fills','sales','rights','erased','nav','opens','closes','path','paths',
                   'summary','enumeration','coverage','cross_min']
    for key in frozen_tables:
        shutil.copyfile(a/(key+'.parquet'),dst/(key+'.parquet'))
    for file in sorted(a.iterdir()):
        if file.suffix in ['.json','.csv']:
            shutil.copyfile(file,dst/file.name)

def compare(a,b,dst):
    assert a!=b and (a/'complete.json').exists() and (b/'complete.json').exists()
    assert load(a/'before.json')==frozen()==load(b/'before.json')
    info=load(a/'complete.json')
    assert info['protocol']==digest(HERE/'protocol.json')
    assert all(digest(HERE/f)==h for f,h in info['code'].items())
    rows=[]
    assert sorted(p.name for p in a.iterdir())==sorted(p.name for p in b.iterdir())
    for f in sorted(a.iterdir()):
        h=digest(f)
        other=digest(b/f.name)
        mode='bytes'
        if h!=other:
            if f.name=='complete.json':
                second=load(b/f.name)
                assert second['base']==info['base'] and second['protocol']==info['protocol']
                assert all(second['code'][k]==v for k,v in info['code'].items())
                mode='same engine'
            elif f.suffix=='.parquet':
                pd.testing.assert_frame_equal(pd.read_parquet(f),pd.read_parquet(b/f.name),check_exact=True)
                mode='values'
            else:
                raise ValueError(f.name)
        rows.append((f.name,h,other,mode))
    dst.mkdir(exist_ok=False)
    write(pd.DataFrame(rows,columns=['file','first','second','match']),dst/'离线比对.csv')
    quote_check(a,dst)
    summaries(a,dst)
    save(dst/'指纹.json',{p.name:digest(p) for p in sorted(dst.iterdir())})
    print('equal tables',len(rows),'outputs',len(list(dst.iterdir())),flush=True)

if __name__=='__main__':
    left,right,target=sys.argv[1:]
    assert all(re.fullmatch('work[0-9]+',s) for s in (left,right))
    assert re.fullmatch('明细[0-9]*',target)
    compare(HERE/left,HERE/right,HERE/target)
