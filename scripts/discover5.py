import json, os, requests
S=requests.Session();S.headers["User-Agent"]="Mozilla/5.0"
out={}
C=[
 "https://www.tpex.org.tw/www/zh-tw/bulletin/exDailyQ?startDate=2026/01/01&endDate=2026/12/11&response=json",
 "https://www.tpex.org.tw/www/zh-tw/afterTrading/exDailyQ?startDate=2026/01/01&endDate=2026/12/11&response=json",
 "https://www.tpex.org.tw/www/zh-tw/exright/exDailyQ?startDate=2026/01/01&endDate=2026/12/11&response=json",
 "https://www.tpex.org.tw/www/zh-tw/bulletin/exrightResult?startDate=2026/01/01&endDate=2026/12/11&response=json",
 "https://www.tpex.org.tw/web/stock/exright/dailyquo/exDailyQ_result.php?l=zh-tw&d=115/01/01&ed=115/12/11&_=1",
 "https://www.tpex.org.tw/web/stock/exright/dailyquo/exDailyQ_result.php?l=zh-tw&d=115/01/01&ed=115/12/11&o=json",
]
for u in C:
    try:
        r=S.get(u,timeout=40);t=r.text
        out[u]={"status":r.status_code,"ctype":r.headers.get("content-type"),"len":len(t),"head":t[:1500]}
    except Exception as e: out[u]={"err":str(e)}
# also scan tpex js for exright paths
import re
try:
    js=S.get("https://www.tpex.org.tw/www/zh-tw/afterTrading/exright",timeout=40).text
    out["page"]=js[:300]; out["paths"]=sorted(set(re.findall(r'["\'](/www/zh-tw/[A-Za-z/]+)["\']',js)))[:200]
except Exception as e: out["page_err"]=str(e)
os.makedirs("data/_discovery",exist_ok=True)
json.dump(out,open("data/_discovery/report5.json","w"),ensure_ascii=False,indent=1)
