"""One-off: print the shape of official stock data sources (no writes)."""
import json
from pipeline.fetch import jget, get
for u in ["https://www.twse.com.tw/rwd/zh/exRight/TWT49UDetail?STK_NO=6592&T=20260630&response=json",
          "https://www.twse.com.tw/rwd/zh/exRight/TWT49UDetail?STK_NO=8112&T=20260706&response=json"]:
    r = get(u, gap=3)
    print("=====", u, r.status_code if r is not None else None)
    print(r.text[:3000] if r is not None else "NONE")
j = jget("https://openapi.twse.com.tw/v1/opendata/t187ap03_L")
print("ap03 keys", list(j[0].keys()))
print([ (r["公司代號"], r["產業別"]) for r in j if r["產業別"] not in [f"{i:02d}" for i in range(1,40)]][:20])
print(sorted({r["產業別"] for r in j}))
import csv, io
r = get("https://mopsfin.twse.com.tw/opendata/t187ap03_O.csv")
rows = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig", "replace"))))
print("ap03O keys", list(rows[0].keys())); print(sorted({x["產業別"] for x in rows}))
