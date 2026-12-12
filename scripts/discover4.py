import os, re, time, json, requests
OUT="data/_discovery/raw4"; os.makedirs(OUT, exist_ok=True)
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (tw-etf-app data refresh)"
res={}
def rec(n,r):
    t=r.content
    res[n]={"url":r.url,"status":r.status_code,"bytes":len(t),"head":t[:1200].decode("utf-8","replace")}
    open(f"{OUT}/{n}","wb").write(t)
def get(n,u,**kw):
    try: r=S.get(u,timeout=40,**kw); rec(n,r)
    except Exception as e: res[n]={"url":u,"err":repr(e)}
    time.sleep(1.3)
def post(n,u,data):
    try: r=S.post(u,data=data,timeout=40,headers={"X-Requested-With":"XMLHttpRequest","Referer":"https://www.twse.com.tw/zh/ETFortune/etfInfo/0050"}); rec(n,r)
    except Exception as e: res[n]={"url":u,"err":repr(e)}
    time.sleep(1.3)
get("t187ap47_O.csv","https://mopsfin.twse.com.tw/opendata/t187ap47_O.csv")
get("tpex_exright_daily.json","https://www.tpex.org.tw/openapi/v1/tpex_exright_daily")
get("tpex_exright_prepost.json","https://www.tpex.org.tw/openapi/v1/tpex_exright_prepost")
get("twt48u.json","https://openapi.twse.com.tw/v1/exchangeReport/TWT48U_ALL")
post("chart_0050_fund.json","https://www.twse.com.tw/zh/ETFortune/ajaxEtfInfoChart",{"id":"0050","startDate":"2025/12/01","endDate":"2026/12/11","type":"fundPric"})
post("chart_00679B_fund.json","https://www.twse.com.tw/zh/ETFortune/ajaxEtfInfoChart",{"id":"00679B","startDate":"2026/11/01","endDate":"2026/12/11","type":"fundPric"})
post("chart_0050_close.json","https://www.twse.com.tw/zh/ETFortune/ajaxEtfInfoChart",{"id":"0050","startDate":"2026/11/01","endDate":"2026/12/11","type":"close"})
post("products_all.json","https://www.twse.com.tw/zh/ETFortune/ajaxProductsResult","")
get("tpex_otc_hist.json","https://www.tpex.org.tw/www/zh-tw/afterTrading/otc?date=2026/12/10&type=EW&response=json")
get("tpex_insti_hist.json","https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&date=2026/12/10&response=json")
get("twse_mi_index_hist.json","https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date=20251210&type=0099P&response=json")
get("tdcc_page.html","https://www.tdcc.com.tw/portal/zh/smWeb/qryStock")
# issuer pages from all_etf.txt
r=S.get("https://mis.twse.com.tw/stock/data/all_etf.txt",timeout=40)
refs={}
for blk in r.json().get("a1",[]):
    m=blk.get("msgArray") or []
    if m: refs[blk.get("refURL","")]=[x["a"] for x in m][:5]
json.dump(refs,open(f"{OUT}/issuer_refs.json","w"),ensure_ascii=False,indent=1)
for i,(u,codes) in enumerate(refs.items()):
    if not u.startswith("http"): continue
    try:
        rr=S.get(u,timeout=30); t=rr.text
        hits=sorted(set(re.findall(r"""["'`]((?:https?:)?/[^"'`\s<>]{0,160}(?:api|Api|API|ajax|json|PCF|pcf|holding|Holding|weight|Weight|portfolio|Portfolio|stock|Stock)[^"'`\s<>]{0,160})["'`]""",t)))
        scripts=sorted(set(re.findall(r'<script[^>]+src="([^"]+)"',t)))
        res[f"issuer_{i}"]={"ref":u,"codes":codes,"final":rr.url,"status":rr.status_code,"bytes":len(t),"hits":hits[:80],"scripts":scripts[:30]}
    except Exception as e:
        res[f"issuer_{i}"]={"ref":u,"err":repr(e)}
    time.sleep(1)
json.dump(res,open(f"{OUT}/report.json","w"),ensure_ascii=False,indent=1)
