import requests,re,urllib.robotparser as r
from urllib.parse import urljoin
from bs4 import BeautifulSoup as B
UA="Mozilla/5.0 (compatible; skidki-astana/1.0; +https://balbaevtemirlan.github.io/skidki/)"
for u in """https://www.zara.com/kz/ru/
https://www.zara.com/kz/ru/s-man-sale-l10847.html
https://www.massimodutti.com/kz/
https://www.massimodutti.com/kz/women/sales-n4310
https://www.massimodutti.com/kz/sale/men-n2091
https://avrora.kz/
https://avrora.kz/tovary/
https://www.thenorthface.kz/
https://intertop.kz/ru-kz/deals/""".split():
    try:
        rb=requests.get(urljoin(u,"/robots.txt"),headers={"User-Agent":UA},timeout=12);p=r.RobotFileParser();p.parse(rb.text.splitlines() if rb.ok else [])
        q=requests.get(u,headers={"User-Agent":UA,"Accept-Language":"ru"},timeout=20);s=B(q.text,"html.parser");t=s.get_text(" ",strip=True)
        print("==",u,"robots",rb.status_code,p.can_fetch(UA,u),"->",q.status_code,q.url[:80],len(q.text),"T",q.text.count("₸"),(s.title.text.strip() if s.title else "")[:60])
        print("   S",[t[max(0,m.start()-50):m.end()+80] for m in re.finditer(r"распродаж|скидк|\bsale\b|-\d\d ?%",t,re.I)][:6])
        print("   L",[(a.get_text(" ",strip=True)[:25],a["href"][:90]) for a in s.select("a[href]") if re.search("sale|rasprod|skidk|распрод|скидк",a["href"]+a.get_text(),re.I)][:8])
    except Exception as x: print("==",u,repr(x)[:110])
