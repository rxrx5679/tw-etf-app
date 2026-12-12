"""Probe public data endpoints from the GitHub runner and record what they return.
Output: data/_discovery/report.json + samples. Used only while building the pipeline."""
import json, os, re, sys, time, datetime as dt
import requests

OUT = "data/_discovery"
os.makedirs(OUT, exist_ok=True)
S = requests.Session()
S.headers["User-Agent"] = "Mozilla/5.0 (tw-etf-app data refresh)"
today = dt.date.today()
d = today - dt.timedelta(days=1)
while d.weekday() >= 5:
    d -= dt.timedelta(days=1)
ymd = d.strftime("%Y%m%d")
roc = f"{d.year-1911}/{d:%m/%d}"

URLS = {
 "twse_swagger": "https://openapi.twse.com.tw/v1/swagger.json",
 "tpex_swagger": "https://www.tpex.org.tw/openapi/swagger.json",
 "twse_t187ap47_L": "https://openapi.twse.com.tw/v1/opendata/t187ap47_L",
 "twse_stock_day_all": "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL",
 "twse_t187ap03_L": "https://openapi.twse.com.tw/v1/opendata/t187ap03_L",
 "mis_all_etf": "https://mis.twse.com.tw/stock/data/all_etf.txt",
 "twse_T86_etf": f"https://www.twse.com.tw/rwd/zh/fund/T86?date={ymd}&selectType=0099P&response=json",
 "twse_T86_all": f"https://www.twse.com.tw/rwd/zh/fund/T86?date={ymd}&selectType=ALL&response=json",
 "twse_TWT49U": f"https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate={d.year}0101&endDate={ymd}&response=json",
 "twse_mi_index_etf": f"https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={ymd}&type=0099P&response=json",
 "tdcc_1_5": "https://opendata.tdcc.com.tw/getOD.ashx?id=1-5",
 "tpex_close": "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes",
 "tpex_3insti": "https://www.tpex.org.tw/openapi/v1/tpex_3insti_daily_trading",
 "tpex_t187ap03_O": "https://mopsfin.twse.com.tw/opendata/t187ap03_O.csv",
 "mopsfin_t187ap47_L": "https://mopsfin.twse.com.tw/opendata/t187ap47_L.csv",
 "twse_products_html": "https://www.twse.com.tw/zh/ETFortune/products",
 "twse_etfinfo_html": "https://www.twse.com.tw/zh/ETFortune/etfInfo/0050",
 "twse_dividendlist_html": "https://www.twse.com.tw/zh/ETFortune/dividendList",
 "tpex_etf_categories_html": "https://www.tpex.org.tw/zh-tw/product/etf/overview/categories.html",
 "tpex_etf_list_html": "https://www.tpex.org.tw/zh-tw/product/etf/overview/list.html",
}

report = {}
def save(name, r):
    body = r.content
    info = {"url": r.url, "status": r.status_code, "ctype": r.headers.get("content-type"), "bytes": len(body)}
    txt = None
    for enc in ("utf-8", "big5", "cp950"):
        try:
            txt = body.decode(enc); info["enc"] = enc; break
        except Exception:
            pass
    txt = txt or body.decode("utf-8", "replace")
    try:
        j = json.loads(txt.lstrip("﻿"))
        if isinstance(j, list):
            info["json_list_len"] = len(j); info["sample"] = j[:3]
        elif isinstance(j, dict):
            info["json_keys"] = list(j.keys())[:40]
            if "paths" in j:
                info["paths"] = sorted(j["paths"].keys())
                with open(f"{OUT}/{name}_paths.json", "w") as f:
                    json.dump({p: {m: (v.get("summary") or v.get("description") or "") for m, v in ops.items() if isinstance(v, dict)} for p, ops in j["paths"].items()}, f, ensure_ascii=False, indent=1)
            else:
                info["sample"] = {k: (v[:3] if isinstance(v, list) else v) for k, v in list(j.items())[:20]}
    except Exception:
        info["head"] = txt[:1500]
        refs = sorted(set(re.findall(r"""["'(]((?:https?://[^"' )]+)?/(?:rwd|api|www|openapi|ajax|data|exchangeReport|ETFortune)[^"' )]{2,200})""", txt)))
        info["refs"] = refs[:300]
        scripts = sorted(set(re.findall(r'<script[^>]+src="([^"]+)"', txt)))
        info["scripts"] = scripts
    report[name] = info

for name, url in URLS.items():
    try:
        r = S.get(url, timeout=40)
        save(name, r)
    except Exception as e:
        report[name] = {"url": url, "error": repr(e)}
    time.sleep(1.5)

# follow JS bundles of html pages to find API paths
for name in [k for k in list(report) if k.endswith("_html")]:
    info = report[name]
    base = info.get("url", "")
    found = set()
    for s in info.get("scripts", [])[:25]:
        u = requests.compat.urljoin(base, s)
        try:
            t = S.get(u, timeout=40).text
            for m in re.findall(r"""["'`]((?:https?:)?/{1,2}[^"'`\s]*?(?:rwd|api|ajax|json|ETFortune|openapi)[^"'`\s]{0,200})["'`]""", t):
                found.add(m)
        except Exception as e:
            found.add("ERR " + u + " " + repr(e))
        time.sleep(0.5)
    info["js_refs"] = sorted(found)[:500]

with open(f"{OUT}/report.json", "w") as f:
    json.dump({"date_probe": ymd, "results": report}, f, ensure_ascii=False, indent=1, default=str)
print(json.dumps({k: (v.get("status"), v.get("bytes"), v.get("error")) for k, v in report.items()}, ensure_ascii=False, indent=1))
