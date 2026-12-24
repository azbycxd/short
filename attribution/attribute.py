"""纯读取归因。无需运行交易引擎或联网。金额计算统一用整数分。"""
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP
import csv, json, hashlib
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
R = ROOT / "results"
D = ROOT / "data"
ZERO = Decimal(0)
def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()
def verify():
    ref = json.loads((ROOT / "verification.json").read_text(encoding="utf8"))["hashes"]
    for name, h in ref.items():
        assert digest(R / name) == h, name
    with (ROOT / "manifest.csv").open(encoding="utf-8-sig") as f:
        manifest = {r['path']:r['sha256'] for r in csv.DictReader(f)}
    for file in ("market.parquet", "index.csv.gz", "bonus.parquet"):
        assert digest(D/file) == manifest["data/"+file], file
    return len(ref)
def cent(x):
    n = Decimal(str(x))*100
    assert n.is_finite() and int(n)==n, x
    return int(n)
def rnd(x):
    return int(x.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
def check_fees(price, qty, date, sell):
    amount = price*qty
    tr = Decimal("0.00001" if date>="2022-04-29" else "0.00002")
    duty = Decimal("0.0005" if date>="2023-08-28" else "0.001") if sell else ZERO
    return (max(500,rnd(amount*Decimal("0.00025"))),rnd(amount*tr),
            rnd(amount*duty),rnd(amount*Decimal("0.0005")))
def read(name):
    return pd.read_csv(R / (name+".csv"))
def get_inputs():
    ac = read("fills")
    ac = ac[(ac.segment=="check") & (ac.strategy=="base")].copy()
    pairs = read("timing_pairs")
    pairs = pairs[pairs.rule=="T3"].set_index("id")
    assert pairs.index.is_unique
    m = read("minute_orders")
    m = m[(m.rule=="T3") & (m.status=="filled")].copy()
    a = m[m.kind=="intra"].copy()
    both = set(pairs.index[pairs.group=="both"])
    b = m[(m.kind=="next") & m.id.isin(both)].copy()
    assert (len(ac),len(a),len(b),len(both))==(74,755,301,301)
    assert set(a.id)&set(m[m.kind=="next"].id)==both
    assert all(x.id.is_unique and x.unknown.isna().all() and x.status.eq("filled").all()
               and x.openpos.eq(False).all() and x.bp.eq(5).all() for x in (ac,a,b))
    return ac,a,b,pairs

def data(codes):
    dates=pd.read_csv(D/"index.csv.gz").date.tolist()
    x=pd.read_parquet(D/"market.parquet",filters=[("code","in",sorted(codes))])
    assert not x.duplicated(["code","i"]).any()
    market={(r.code,int(r.i)):r for r in x.itertuples(index=False)}
    rights=pd.read_parquet(D/"bonus.parquet")
    return dates, market, {(r.code,r.date):r for r in rights.itertuples()}

def dissect(source, orders, pairs, dates, market, rights):
    out=[]
    for r in orders.itertuples():
        i,j,t=map(int,(r.buy,r.sell,r.T))
        q,sq=int(r.q),int(r.sell_q)
        assert i<j and q==sq and r.sell_time=="open"
        x=market[r.code,i]
        assert x.tradestatus==1 and x.volume>0 and market[r.code,j].tradestatus==1
        entry,close,exitpx=map(cent,(r.price,x.close,r.sell_px))
        assert cent(market[r.code,j].open)==exitpx
        if source!="盘中":assert cent(x.open)==entry and i==t+1
        else:assert i==t
        k=i+1
        while k<=j and market[r.code,k].tradestatus==0:k+=1
        assert k<=j and market[r.code,k].tradestatus==1 and market[r.code,k].volume>0
        op=cent(market[r.code,k].open)
        distribution=0
        to_open=0
        exdates=[]
        for day in range(i+1,j+1):
            e=rights.get((r.code,dates[day]))
            if e is None:continue
            assert e.stock==0, "本次样本没有送转，若其他批次含送转需另行拆账"
            div=rnd(Decimal(str(e.cash))*q*80)
            distribution+=div
            if day<=k:to_open+=div
            exdates.append(dates[day])
        assert distribution==cent(r.dividend)
        fb,fs=cent(r.buy_fee),cent(r.sell_fee)
        bfees,sfees=check_fees(entry,q,dates[i],False),check_fees(exitpx,sq,dates[j],True)
        assert sum(bfees)==fb and sum(sfees)==fs
        commission,transfer,stamp,friction=[u+v for u,v in zip(bfees,sfees)]
        paid=cent(r.paid)
        assert entry*q+fb==paid and exitpx*sq-fs==cent(r.received)
        p1=(close-entry)*q
        p2=(op-close)*q
        p3=(exitpx-op)*q
        before=p1+p2+p3+distribution
        net=cent(r.pnl)
        diff=before-fb-fs-net
        assert diff==0 and cent(r.received)+distribution-paid==net
        if source=="账户":
            group="复核期万元基础账户"; confirm="不适用"
            assert cent(r.cash)+net==cent(r.postcash)
        else:
            y=pairs.loc[r.id]
            assert cent(y.A if source=="盘中" else y.B)==net
            assert j==t+3 and cent(y.C)==cent(market[r.code,t].close)
            day=market[r.code,t]
            below=day.close<=y.H+1e-7
            top=day.high>day.low and 3*(day.close-day.low)>=2*(day.high-day.low)-1e-7
            confirm="收盘≤H" if below else "收盘>H但未进上三分之一" if not top else "确认通过"
            assert (y.group=="close_fail")==(below or not top)
            assert bool(r.stand)==(not below and top)
            group=y.group
        cumulative=p1+p2+to_open
        turn="无"
        if p1>0 and net<0:
            turn=("仅费用后转亏" if before>=0 else
                  "次开已亏且卖前毛亏" if cumulative<0 else "次开未亏而后续毛亏")
        out.append(dict(source=source,id=r.id,code=r.code,group=group,confirm=confirm,
            T=dates[t],H=r.H if source=="账户" else y.H,
            buy=dates[i],clock=r.fill_time,price=entry,q=q,paid=paid,close=close,
            nextday=dates[i+1],openday=dates[k],delay=k-i-1,op=op,
            sell=dates[j],exit=exitpx,sq=sq,received=cent(r.received),
            p1=p1,p2=p2,p3=p3,p4=-fb-fs,buyfee=fb,sellfee=fs,commission=commission,
            transfer=transfer,stamp=stamp,friction=friction,exdate="|".join(exdates),
            dividend=distribution,stock=0,earlydiv=to_open,atopen=cumulative,markclose=p1-fb,pricepnl=p1+p2+p3,
            prefee=before,net=net,delta=diff,turn=turn,
            result="净赚" if net>0 else "净亏" if net<0 else "持平",
            severe=100*net < -3*paid))
    return pd.DataFrame(out).sort_values(["buy","clock","id"]).reset_index(drop=True)

stages={"p1":"①买入至收盘","p2":"②收盘至次开","p3":"③次开至卖出",
        "p4":"④费用与摩擦","dividend":"现金红利（税后）","stock":"送转金额",
        "pricepnl":"纯价差","prefee":"扣费前含权益","net":"原净盈亏"}
fields={"source":"样本","id":"事件ID","code":"证券","group":"原分组","confirm":"T日确认分类",
    "T":"突破日","H":"原前高H元","buy":"买入日","clock":"原模拟成交时点","price":"买价元",
    "q":"买入股数","paid":"实付元","close":"买入日收盘元","nextday":"次一交易日",
    "openday":"下次实际开盘日","delay":"顺延交易日数","op":"下次实际开盘元",
    "sell":"卖出日","exit":"卖价元","sq":"卖出股数","received":"卖出实收元",
    "buyfee":"买费含摩擦元","sellfee":"卖费含摩擦元","commission":"双边佣金元",
    "transfer":"过户费元","stamp":"印花税元","friction":"摩擦元","exdate":"除权息日",
    "atopen":"次开累计含权益未扣费元","earlydiv":"其中次开前已除息红利元","markclose":"收盘扣买费浮盈亏元",
    "delta":"对账差额元","turn":"当日浮盈后转亏分类",
    "result":"最终结果","severe":"原口径严重亏损",**{k:v+"元" for k,v in stages.items()}}
amounts=list(stages)+["price","paid","close","op","exit","received","buyfee","sellfee",
                      "commission","transfer","stamp","friction","atopen","earlydiv","markclose","delta"]
def details(x):
    a=x.copy()
    for k in stages:a[stages[k]+"收益率%"]=100*a[k]/a.paid
    a[amounts]=a[amounts]/100
    return a.rename(columns=fields)
def summary(sets):
    stats=[];moves=[]
    for name,x in sets.items():
        for title,s in [("全部",x),("最终盈利",x[x.net>0]),("最终亏损",x[x.net<0]),
                        ("最终持平",x[x.net==0]),("严重亏损",x[x.severe])]:
            if s.empty:continue
            for k,st in stages.items():
                v=s[k]; pct=100*v/s.paid
                stats.append([name,title,st,len(s),v.sum()/100,v.mean()/100,v.median()/100,
                              pct.mean(),pct.median(),int((v>0).sum()),int((v==0).sum()),
                              int((v<0).sum()),100*(v>0).mean()])
        L=x[x.net<0];G=x[x.p1>0];Q=G[G.net<0]
        moves.append([name,len(x),len(L),sum(L.p1<0),sum(L.p1==0),len(G),sum(G.atopen<0),
                      len(Q),sum(Q.turn=="次开已亏且卖前毛亏"),sum(Q.turn=="次开未亏而后续毛亏"),
                      sum(Q.turn=="仅费用后转亏"),sum((G.atopen<0)&(G.net>=0)),
                      sum((x.p1<0)&(x.net>0)),len(x[x.severe]),sum(Q.atopen<0),sum(Q.atopen>=0),
                      sum(L.markclose<0),sum(x.markclose>0),sum((x.markclose>0)&(x.net<0))])
        assert len(Q)==sum(Q.turn!='无')
    return pd.DataFrame(stats,columns="样本 分层 阶段 笔数 累计元 平均元 中位元 平均收益率% 中位收益率% 正数笔数 持平笔数 负数笔数 正数比例%".split()),pd.DataFrame(moves,columns="样本 总笔数 最终亏损 当日已浮亏且最终亏 当日持平且最终亏 当日浮盈 当日浮盈次开已亏 当日浮盈最终净亏 次开已亏且卖前毛亏 次开未亏而后续毛亏 仅费用后转亏 次开已亏但最终未亏 当日浮亏最终净赚 严重亏损 当日浮盈次开已亏且最终净亏 当日浮盈次开未亏且最终净亏 收盘扣买费已亏且最终亏 收盘扣买费仍盈利 收盘扣买费仍盈利后净亏".split())
def pair(a,b):
    a=a.set_index("id").sort_index();b=b.set_index("id").sort_index()
    assert a.index.equals(b.index)
    assert (a.sell==b.sell).all() and (a.exit==b.exit).all()
    assert (a.openday==b.buy).all() and (a.op==b.price).all()
    c=pd.DataFrame(index=a.index)
    for label,f in [("盘中",a),("次日",b)]:
        c[label+"买入股数"]=f.q
        c[label+"买价元"]=f.price/100
        for k in stages:c[label+stages[k]+"元"]=f[k]/100
    c["共同卖出日"]=a.sell
    c["共同卖价元"]=a.exit/100
    early=(a.op-a.price)*a.q
    size=(a.exit-a.op)*(a.q-b.q)
    fees=a.p4-b.p4
    div=a.dividend-b.dividend
    diff=a.net-b.net
    assert (early+size+fees+div==diff).all()
    for name,n in [("先买至次日开盘",early),("共同持有时段股数差",size),("费用贡献差",fees),
                   ("权益差",div),("盘中减次日净额",diff),("配对复核差",early+size+fees+div-diff)]:
        c[name+"元"]=n/100
    c["两笔收益率差百分点"]=100*(a.net/a.paid-b.net/b.paid)
    c.index.name="事件ID"
    return c.reset_index()
def save(x,p):
    x.round(8).to_csv(p,index=False,encoding="utf-8-sig",lineterminator="\n")
def main():
    assert __debug__, "需启用断言"
    count=verify()
    A,M,B,P=get_inputs()
    ref=data(set(A.code)|set(M.code))
    a,m,b=[dissect(src,y,P,*ref) for src,y in [("账户",A),("盘中",M),("次日",B)]]
    f=m[m.group=="close_fail"];u=m[m.group=="both"]
    assert (a.net.cumsum()+1000000).tolist()==[cent(x) for x in A.postcash]
    equity=read('equity')
    eq=equity[(equity.segment=='check') & (equity.strategy=='base')].set_index('date')
    assert [cent(eq.loc[r.buy,'equity']) for r in a.itertuples()]==[
        cent(c)+r.markclose for c,r in zip(A.cash,a.itertuples())]
    assert (a.net.sum(),m.net.sum(),f.net.sum(),u.net.sum(),b.net.sum())==(-139302,-1092704,-1294281,-191358,-297323)
    assert (len(f),len(u),sum(f.confirm=="收盘≤H"))==(323,301,243)
    sets={"万元账户":a,"T3盘中":m,"确认失败":f,
          "收盘≤H":f[f.confirm=="收盘≤H"],"收盘>H但位置不足":f[f.confirm!="收盘≤H"],
          "配对盘中":u,"配对次日":b}
    stats,turns=summary(sets);matched=pair(u,b)
    assert count==verify()
    folder=HERE/"details"
    tables=[]
    for name,df in [("01_万元账户74笔",details(a)),("02_T3盘中755笔",details(m)),
                    ("03_确认失败323笔",details(f)),("04_配对次日301笔",details(b)),
                    ("05_同事件配对差额301组",matched),("06_阶段统计",stats),("07_转亏统计",turns)]:
        tables.append((name+".csv",df))
    if folder.exists():
        if all((folder/n).is_file() and (folder/n).read_bytes()==
               d.round(8).to_csv(index=False,lineterminator="\n").encode('utf-8-sig')
               for n,d in tables):
            print("All attribution files reproduced exactly.")
            return
        n=2
        while (HERE/f"details_{n}").exists():n+=1
        folder=HERE/f"details_{n}"
    folder.mkdir()
    for name,df in tables:save(df,folder/name)
    print(folder.name, count, "reference files verified")
    print(turns.to_string(index=False))
    print(matched.iloc[:,-7:].agg(["sum","mean","median"]).round(3).to_string())
    print(matched["盘中减次日净额元"].apply(lambda v: (v>0)-(v<0)).value_counts().to_dict())
    for name,x in sets.items():
        print(name)
        print(x.groupby("result")[["p1","p2","p3","p4","dividend","net"]].sum()/100)
        print("severe",len(x[x.severe]),(x[x.severe][["p1","p2","p3","p4","dividend","net"]].sum()/100).tolist())
if __name__=="__main__":main()
