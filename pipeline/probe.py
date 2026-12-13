"""One-off: print the shape of official stock data sources (no writes)."""
import json, datetime as dt
from pipeline.fetch import jget, csvget, get

def show(name, x, n=2):
    print("=====", name)
    if x is None: print("NONE"); return
    if isinstance(x, list):
        print("rows", len(x)); [print(json.dumps(r, ensure_ascii=False)[:600]) for r in x[:n]]; return
    print("keys", list(x.keys())[:20], "stat", x.get("stat"))
    for k in ("fields",):
        if k in x: print("fields", x[k])
    if "data" in x: print("data", len(x["data"])); [print(r) for r in x["data"][:n]]
    for t in x.get("tables", [])[:12]:
        print("-- table", t.get("title"), "fields", t.get("fields"), "n", len(t.get("data") or []))
        for r in (t.get("data") or [])[:n]: print("   ", r)

d = dt.date.today() - dt.timedelta(days=1)
while d.weekday() >= 5: d -= dt.timedelta(days=1)
show("t187ap03_L", jget("https://openapi.twse.com.tw/v1/opendata/t187ap03_L"))
show("mopsfin_t187ap03_O", jget("https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O"))
show("t187ap03_O csv", csvget("https://mopsfin.twse.com.tw/opendata/t187ap03_O.csv"))
show("MI_INDEX ALLBUT0999", jget(f"https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={d:%Y%m%d}&type=ALLBUT0999&response=json", gap=3), 1)
for ty in ("AL", "EW", "02"):
    show("tpex otc " + ty, jget(f"https://www.tpex.org.tw/www/zh-tw/afterTrading/otc?date={d:%Y/%m/%d}&type={ty}&response=json", gap=3), 2)
show("T86 ALLBUT0999", jget(f"https://www.twse.com.tw/rwd/zh/fund/T86?date={d:%Y%m%d}&selectType=ALLBUT0999&response=json", gap=3))
for s in ("AL", "EW"):
    show("tpex insti " + s, jget(f"https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect={s}&date={d:%Y/%m/%d}&response=json", gap=3))
show("tpex_3insti openapi", jget("https://www.tpex.org.tw/openapi/v1/tpex_3insti_daily_trading"), 1)
j = jget(f"https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate={d.year}0101&endDate={d.year}1231&response=json", gap=3)
show("TWT49U", j, 2)
if j and j.get("data"):
    f = j["fields"]; ik = next(i for i, x in enumerate(f) if "權/息" in x)
    mixed = [r for r in j["data"] if r[ik].strip() == "權息"][:2]
    print("mixed", mixed)
show("exDailyQ", jget(f"https://www.tpex.org.tw/www/zh-tw/bulletin/exDailyQ?startDate={d.year}/01/01&endDate={d.year}/12/31&response=json", gap=3), 2)
show("BWIBBU_ALL", jget("https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL"), 2)
show("tpex peratio", jget("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_peratio_analysis"), 2)
show("t187ap45_L", jget("https://openapi.twse.com.tw/v1/opendata/t187ap45_L"), 2)
show("STOCK_DAY_ALL", jget("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"), 2)
q = jget("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes") or []
show("tpex quotes", q, 2)
tdcc = csvget("https://opendata.tdcc.com.tw/getOD.ashx?id=1-5", gap=2)
print("tdcc rows", len(tdcc), "codes", len({r.get('證券代號') for r in tdcc}))
