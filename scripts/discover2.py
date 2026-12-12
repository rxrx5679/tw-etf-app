import os, re, time, json, requests
OUT="data/_discovery/raw"; os.makedirs(OUT, exist_ok=True)
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (tw-etf-app data refresh)"
U={
 "twse_etfinfo_0050.html":"https://www.twse.com.tw/zh/ETFortune/etfInfo/0050",
 "twse_products.html":"https://www.twse.com.tw/zh/ETFortune/products",
 "twse_codeEtf.json":"https://www.twse.com.tw/rwd/api/codeEtf",
 "tpex_menu.json":"https://www.tpex.org.tw/data/menu/zh-tw/menu.json",
 "tpex_etf_list.html":"https://www.tpex.org.tw/zh-tw/product/etf/overview/list.html",
 "tpex_codeQuery.json":"https://www.tpex.org.tw/api/codeQuery",
}
for n,u in U.items():
    try:
        r=S.get(u,timeout=40); open(f"{OUT}/{n}","wb").write(r.content); print(n,r.status_code,len(r.content))
    except Exception as e: print(n,"ERR",e)
    time.sleep(1.5)
# dividendList: keep only scripts portion summary (file is big): save first 300KB and regex hits
r=S.get("https://www.twse.com.tw/zh/ETFortune/dividendList",timeout=60)
t=r.text
open(f"{OUT}/twse_dividendlist_head.html","w").write(t[:200000])
hits=sorted(set(re.findall(r"""(/rwd/[^"'\s<>]{3,160}|ajax[A-Za-z_]+[^"'\s<>]{0,120})""",t)))
open(f"{OUT}/twse_dividendlist_hits.txt","w").write("\n".join(hits))
for n in ["twse_etfinfo_0050.html","twse_products.html","tpex_etf_list.html"]:
    t=open(f"{OUT}/{n}",encoding="utf-8",errors="replace").read()
    hits=sorted(set(re.findall(r"""(/rwd/[^"'\s<>]{3,160}|/www/[^"'\s<>]{3,160}|ajax[A-Za-z_]+[^"'\s<>]{0,120}|/api/[^"'\s<>]{3,120})""",t)))
    open(f"{OUT}/{n}.hits.txt","w").write("\n".join(hits))
