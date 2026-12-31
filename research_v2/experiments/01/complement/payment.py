"""Query only ex-dates actually held but missing from the original payment cache."""
from pathlib import Path
import sys,os,csv
HERE=Path(__file__).resolve().parent
os.chdir(HERE.parents[2])
sys.path.insert(0,str(Path.cwd()))
import fetch
import baostock as bs
cache=HERE/'work'/'pay'
cache.mkdir(exist_ok=True)
with (cache.parent/'missing_pay.csv').open(encoding='utf8') as f:
    needs={(row['code'],row['date'][:4]) for row in csv.DictReader(f)}
if needs:
    fetch.socket.setdefaulttimeout(30)
    fetch.connect()
    try:
        for c,y in sorted(needs):
            rows=fetch.read(bs.query_dividend_data(c,y,'operate'))
            dates=rows[0].index('dividOperateDate'),rows[0].index('dividPayDate')
            print(c,[(row[dates[0]],row[dates[1]]) for row in rows[1:]])
            with (cache/(c+'_'+y+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
                csv.writer(f).writerows(rows)
    finally:bs.logout()
