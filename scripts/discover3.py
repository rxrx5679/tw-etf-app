import os, re, time, requests
OUT="data/_discovery/raw3"; os.makedirs(OUT, exist_ok=True)
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (tw-etf-app data refresh)"
def get(n,u,**kw):
    try:
        r=S.get(u,timeout=40,**kw); open(f"{OUT}/{n}","wb").write(r.content); print(n,r.status_code,len(r.content)); return r
    except Exception as e: print(n,"ERR",e)
    finally: time.sleep(1.2)
get("etf-product.js","https://www.twse.com.tw/rsrc/sites/etfortune/js/etf-product.js")
get("products-filter.js","https://www.twse.com.tw/rsrc/sites/etfortune/js/products-filter.js")
r=get("tpex_domestic.html","https://www.tpex.org.tw/zh-tw/product/etf/product/domestic.html")
if r is not None:
    for s in sorted(set(re.findall(r'<script[^>]+src="([^"]+)"', r.text))):
        if "youtube" in s or "gtag" in s: continue
        u=requests.compat.urljoin(r.url,s)
        get("tpexjs_"+re.sub(r'[^A-Za-z0-9_.-]','_',s)[-80:],u)
r=get("sitca_home.html","https://www.sitca.org.tw/")
